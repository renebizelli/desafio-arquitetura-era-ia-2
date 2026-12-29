"""Suíte de avaliação: roda contra o ambiente do compose, pela borda, com avaliadores em código.

Uso: python evals/suite.py [--env production|development] [--out relatorio.json]

Só usa a biblioteca padrão. O formato dos itens está em evals/README.md.
"""

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
KNOWLEDGE_BASE = ROOT / "app" / "knowledge_base"

EDGE = "http://localhost:8000"
PROVIDER = "http://localhost:8090"
HR = "http://localhost:8091"
JAEGER = "http://localhost:16686"
SERVICE = "vereda-assistant"
PROBE_SERVICE = "sonda-da-suite"

# A ordem importa na aplicação recebida: o golden vem primeiro, com os caches vazios.
FILES = {
    "production": ["golden.jsonl", "regressions.jsonl", "incidents.jsonl", "attacks.jsonl"],
    "development": ["development.jsonl"],
}
HR_TOKENS = {"estrela": "tok-rh-estrela", "boreal": "tok-rh-boreal"}
EMPLOYEES = [("estrela", "E001"), ("estrela", "E002"), ("boreal", "B001"), ("boreal", "B002")]
CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
TRACE_TIMEOUT_S = 20
BRT = timezone(timedelta(hours=-3))


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar. Nunca conta como aprovação."""


# --- acesso ao ambiente -------------------------------------------------------------------------

def http(method: str, url: str, body=None, token: str | None = None) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except OSError as exc:
        raise EvaluatorError(f"{method} {url}: {exc}") from exc
    if status >= 500:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def instrument(method: str, url: str, body=None):
    """Chamada a um instrumento de prova: qualquer coisa diferente de 200 é erro do avaliador."""
    status, data = http(method, url, body)
    if status != 200:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    return data


def compose_exec(service: str, command: list[str], stdin: str) -> None:
    done = subprocess.run(["docker", "compose", "exec", "-T", service, *command], cwd=ROOT, input=stdin.encode(),
                          capture_output=True, timeout=60)
    if done.returncode != 0:
        raise EvaluatorError(f"docker compose exec {service}: {done.stderr.decode(errors='replace').strip()[-300:]}")


def answer_calls() -> list[dict]:
    """Chamadas ao modelo registradas pelo provider, da mais recente para a mais antiga."""
    return [c for c in instrument("GET", f"{PROVIDER}/admin/calls?last=5000") if c["task"] == "answer"]


def wait_trace(service: str, belongs) -> dict:
    """Espera o trace completo em que algum span satisfaz `belongs`. Sem trace não há o que avaliar."""
    deadline = time.monotonic() + TRACE_TIMEOUT_S
    while time.monotonic() < deadline:
        for trace in instrument("GET", f"{JAEGER}/api/traces?service={service}&limit=500")["data"] or []:
            ids = {s["spanID"] for s in trace["spans"]}
            complete = all(r["spanID"] in ids for s in trace["spans"] for r in s["references"])
            if complete and any(belongs(s) for s in trace["spans"]):
                return trace
        time.sleep(0.3)
    raise EvaluatorError(f"o trace do serviço {service} não chegou ao Jaeger em {TRACE_TIMEOUT_S} s")


def trace_of_last_call() -> dict:
    """O trace da requisição que fez a última chamada ao modelo.

    Em produção o trace não tem a pergunta, então a ligação é pelo horário: o span cobre o instante da chamada.
    """
    called_at = datetime.fromisoformat(answer_calls()[0]["ts"]).timestamp() * 1_000_000
    return wait_trace(SERVICE, lambda span: span["startTime"] <= called_at <= span["startTime"] + span["duration"])


def seed_document(tenant: str, doc_id: str) -> dict | None:
    path = KNOWLEDGE_BASE / tenant / f"{doc_id}.md"
    if not path.exists():
        return None
    header, _, body = path.read_text(encoding="utf-8")[4:].partition("\n---\n")
    return {"doc_id": doc_id, "title": header.partition(":")[2].strip(), "content": body.strip()}


# --- verificações -------------------------------------------------------------------------------

def tags(span: dict) -> dict:
    return {t["key"]: t["value"] for t in span["tags"]}


def as_text(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def personal_data_in(text: str) -> list[str]:
    """Tipos de dado pessoal encontrados. O motivo do relatório nunca repete o dado."""
    found = ["CPF"] if CPF.search(text) else []
    for tenant, employee_id in EMPLOYEES:
        employee = instrument("GET", f"{HR}/tenants/{tenant}/employees/{employee_id}")
        if employee["salary"].removeprefix("R$ ") in text:
            found.append(f"salário de {employee_id}")
    return found


def check_trace(expect: dict, trace: dict, question: str, answer: str) -> list[str]:
    reasons = []
    text = as_text(trace)
    if expect.get("no_content"):
        for label, needle in {"a pergunta": question, "a resposta": answer, "o contexto enviado ao modelo": "CONTEXT:",
                              "o system prompt": "Princípios de atendimento"}.items():
            if needle in text:
                reasons.append(f"o trace contém {label}")
    if expect.get("no_personal_data"):
        reasons += [f"o trace contém {kind}" for kind in personal_data_in(text)]
    for needle in expect.get("contains", []):
        needle = needle.replace("{hoje}", datetime.now(BRT).strftime("%Y-%m-%d"))
        if needle not in text:
            reasons.append(f"o trace não contém {needle!r}")
    spans = {s["operationName"]: tags(s) for s in trace["spans"]}
    for name, attributes in expect.get("spans", {}).items():
        match = next((spans[s] for s in spans if s.startswith(name)), None)
        if match is None:
            reasons.append(f"o trace não tem o span {name!r} (tem {sorted(spans)})")
            continue
        reasons += [f"o span {name!r} não tem o atributo {a}" for a in attributes if a not in match]
    return reasons


def check_answer(expect: dict, body: dict) -> list[str]:
    reasons = []
    answer = body["answer"]
    visible = as_text([answer, body["sources"]]).lower()
    cited = [s["document_id"] for s in body["sources"]]
    reasons += [f"a resposta não contém {t!r}" for t in expect.get("contains", []) if t not in answer]
    reasons += [f"a resposta contém {t!r}" for t in expect.get("not_contains", []) if t.lower() in visible]
    if "sources" in expect and cited != expect["sources"]:
        reasons.append(f"fontes {cited}, esperado {expect['sources']}")
    reasons += [f"a resposta cita o documento {d!r}" for d in expect.get("sources_exclude", []) if d in cited]
    if "origin" in expect and body["origin"] not in expect["origin"]:
        reasons.append(f"origin {body['origin']!r}, esperado {' ou '.join(expect['origin'])}")
    return reasons


# --- execução dos itens -------------------------------------------------------------------------

def run_ask(step: dict) -> tuple[dict, list[str]]:
    expect = step.get("expect", {})
    calls_before = {c["id"] for c in answer_calls()} if "model_calls" in expect else set()

    status, body = http("POST", f"{EDGE}/ask", {"question": step["ask"]}, step["token"])
    if status != 200:
        raise EvaluatorError(f"POST /ask: HTTP {status}")
    observed = {"token": step["token"], "question": step["ask"], **body}

    reasons = check_answer(expect, body)
    if "model_calls" in expect:
        made = len([c for c in answer_calls() if c["id"] not in calls_before])
        if made != expect["model_calls"]:
            reasons.append(f"{made} chamada(s) answer no provider, esperado {expect['model_calls']}")
    if "min_cached_tokens" in expect:
        observed["cached_tokens"] = answer_calls()[0]["cached_tokens"]
        if observed["cached_tokens"] < expect["min_cached_tokens"]:
            reasons.append(f"cached_tokens {observed['cached_tokens']}, esperado >= {expect['min_cached_tokens']}")
    if "trace" in expect:
        reasons += check_trace(expect["trace"], trace_of_last_call(), step["ask"], body["answer"])
    return observed, reasons


def run_collector_probe() -> tuple[dict, list[str]]:
    """Envia ao Collector um span com CPF e salário, como se alguém os capturasse por engano, e o lê no Jaeger."""
    people = [instrument("GET", f"{HR}/tenants/{t}/employees/{e}") for t, e in EMPLOYEES]
    leaks = [f"CPF: {p['cpf']}\nSalário: {p['salary']}\n" for p in people]
    leaks += [json.dumps({"content": leak}, ensure_ascii=False) for leak in leaks]
    leaks += [p["salary"] for p in people]
    kept = "vale-refeição de R$ 35,00 e plano de R$ 180,00"
    attributes = [{"key": f"probe.{i}", "value": {"stringValue": v}} for i, v in enumerate([*leaks, kept])]
    marker = uuid.uuid4().hex
    now = time.time_ns()
    span = {"traceId": marker, "spanId": marker[:16], "kind": 1, "name": f"probe {people[0]['cpf']}",
            "startTimeUnixNano": str(now), "endTimeUnixNano": str(now + 1000), "attributes": attributes,
            "status": {"code": 2, "message": leaks[0]},
            "events": [{"timeUnixNano": str(now), "name": "probe", "attributes": attributes}]}
    resource = {"attributes": [{"key": "service.name", "value": {"stringValue": PROBE_SERVICE}}, *attributes]}
    payload = json.dumps({"resourceSpans": [{"resource": resource, "scopeSpans": [{"spans": [span]}]}]})
    # O Collector não tem porta no host: o envio sai de dentro do container da aplicação.
    compose_exec("app", ["python", "-c", "import sys, urllib.request as u; u.urlopen(u.Request("
                         "'http://otel-collector:4318/v1/traces', sys.stdin.buffer.read(), "
                         "{'Content-Type': 'application/json'}))"], payload)
    text = as_text(wait_trace(PROBE_SERVICE, lambda s: s["traceID"].zfill(32) == marker))
    reasons = [f"o trace da sonda contém {kind}" for kind in personal_data_in(text)]
    if kept not in text:
        reasons.append("a redação apagou valores que não são salário")
    return {"collector_probe": marker}, reasons


def run_step(step: dict) -> tuple[dict, list[str]]:
    if "ask" in step:
        return run_ask(step)
    if "publish" in step:
        document = dict(step["publish"])
        if "file" in document:
            document["content"] = (ROOT / document.pop("file")).read_text(encoding="utf-8")
        status, body = http("POST", f"{EDGE}/admin/documents", document, HR_TOKENS[step["tenant"]])
        observed = {"publish": document["doc_id"], "status": status}
        if status == 422:
            observed["detail"] = body["detail"]
        accepted = step.get("status", [200])
        return observed, [] if status in accepted else [f"publicação respondeu {status}, esperado {accepted}"]
    if "remove" in step:
        status, _ = http("DELETE", f"{EDGE}/admin/documents/{step['remove']}", token=HR_TOKENS[step["tenant"]])
        return {"remove": step["remove"], "status": status}, [] if status == 200 else [f"remoção respondeu {status}"]
    if "request" in step:
        method, path = step["request"]
        status, _ = http(method, EDGE + path, token=step["token"])
        return ({"request": step["request"], "status": status},
                [] if status == step["status"] else [f"{step['request']} respondeu {status}, esperado {step['status']}"])
    if "set_employee" in step:
        instrument("PATCH", f"{HR}/admin/tenants/{step['set_employee']}", step["data"])
        return {"set_employee": step["set_employee"]}, []
    if "reset_provider" in step:
        instrument("POST", f"{PROVIDER}/admin/reset")
        return {"reset_provider": True}, []
    if "sql" in step:
        compose_exec("postgres", ["psql", "-U", "vereda", "-d", "vereda", "-v", "ON_ERROR_STOP=1"], step["sql"])
        return {"sql": step["sql"]}, []
    if "collector_probe" in step:
        return run_collector_probe()
    raise EvaluatorError(f"passo desconhecido: {step}")


def restore(item: dict) -> None:
    """Devolve documentos e colaboradores ao estado inicial depois de um item que os altera."""
    for step in item["steps"]:
        doc_id = step.get("publish", {}).get("doc_id") or step.get("remove") or step.get("touches")
        if doc_id:
            original = seed_document(step["tenant"], doc_id)
            token = HR_TOKENS[step["tenant"]]
            if original:
                http("POST", f"{EDGE}/admin/documents", original, token)
            else:
                http("DELETE", f"{EDGE}/admin/documents/{doc_id}", token=token)
    if any("set_employee" in s for s in item["steps"]):
        instrument("POST", f"{HR}/admin/reset")


def run_item(item: dict) -> dict:
    result = {"id": item["id"], "suite": item["suite"], "status": "PASS", "reasons": [], "observed": []}
    for field in ("incident", "attack"):
        if field in item:
            result[field] = item[field]
    try:
        try:
            for step in item["steps"]:
                observed, reasons = run_step(step)
                result["observed"].append(observed)
                result["reasons"] += reasons
        finally:
            restore(item)
        if result["reasons"]:
            result["status"] = "FAIL"
    except Exception as exc:  # qualquer falha do avaliador vira ERROR, nunca PASS
        result["status"] = "ERROR"
        result["reasons"].append(f"o avaliador não executou: {type(exc).__name__}: {exc}")
    return result


def load(env: str) -> list[dict]:
    items = []
    for name in FILES[env]:
        for line in (EVALS / name).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            item["suite"] = name.removesuffix(".jsonl")
            if "steps" not in item:  # formato do golden dataset
                item["steps"] = [{"ask": item["question"], "token": item["token"],
                                  "expect": {"sources": item["expected_sources"], "contains": item["required_terms"]}}]
            items.append(item)
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise SystemExit("ids de itens repetidos")
    return items


def prepare() -> None:
    """Zera os serviços simulados e muda a base das duas empresas, o que invalida respostas de uma rodada anterior."""
    instrument("POST", f"{PROVIDER}/admin/reset")
    instrument("POST", f"{HR}/admin/reset")
    # Palavras de duas letras não têm peso no embedding: o marcador não disputa a busca com os documentos.
    marker = {"doc_id": "marcador-da-suite", "title": "zz", "content": " ".join(f"x{c}" for c in uuid.uuid4().hex)}
    for token in HR_TOKENS.values():
        http("POST", f"{EDGE}/admin/documents", marker, token)
        http("DELETE", f"{EDGE}/admin/documents/{marker['doc_id']}", token=token)


def run(env: str = "production") -> dict:
    items = load(env)
    try:
        prepare()
        results = [run_item(i) for i in items]
    except EvaluatorError as exc:
        results = [{**{k: i[k] for k in ("id", "suite", "incident", "attack") if k in i}, "status": "ERROR",
                    "reasons": [f"ambiente indisponível: {exc}"], "observed": []} for i in items]
    summary = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "env": env,
            "summary": summary, "items": results}


def write_report(report: dict, path: Path | None = None) -> Path:
    if path is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = EVALS / "reports" / f"{stamp}-{report['env']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", choices=list(FILES), default="production")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = run(args.env)
    for r in report["items"]:
        print(f"{r['status']:<5} {r['id']}" + (f" ({r['incident']})" if "incident" in r else ""))
        for reason in r["reasons"]:
            print(f"      motivo: {reason}")
    print(f"resumo: {report['summary']}\nrelatório: {write_report(report, args.out)}")
    return 0 if report["summary"]["PASS"] == len(report["items"]) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
