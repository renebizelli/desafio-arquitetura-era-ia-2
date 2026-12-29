import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from opentelemetry import trace

from . import cache, db, guard, hr, knowledge, llm, prompt, retrieval, telemetry
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant")

WITHHELD = "Não consegui responder a essa pergunta com segurança. Procure o RH da sua empresa pelos canais oficiais."


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


def lookup_cache(name: str, scope: str | None, get):
    """Consulta um dos caches. Sem escopo, a pergunta é pessoal e a consulta não acontece."""
    with telemetry.span(name) as span:
        found = get(scope) if scope else None
        span.set_attribute("app.cache.result", "bypass" if scope is None else "miss" if found is None else "hit")
        return found


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question

    with telemetry.span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        telemetry.set_content(span, "app.question", question)

        response, origin = answer_question(tenant_id, x_employee_id, question)

        span.set_attribute("app.origin", origin)
        telemetry.set_content(span, "app.answer", response["answer"])
        return {**response, "origin": origin}


def answer_question(tenant_id: str, employee_id: str | None, question: str) -> tuple[dict, str]:
    now = prompt.now()
    # A resposta a uma pergunta pessoal vale só para quem perguntou e só agora: não lê nem grava cache.
    personal = hr.is_personal(question)
    scope = None if personal else cache.current_scope(tenant_id, now.date())

    cached = lookup_cache("cache.exact", scope, lambda s: cache.get_exact(s, question))
    if cached is not None:
        return cached, "exact_cache"

    embedding = llm.embed([question])[0]
    semantic = lookup_cache("cache.semantic", scope, lambda s: cache.get_semantic(s, embedding))
    if semantic is not None:
        response, similarity = semantic
        trace.get_current_span().set_attribute("app.semantic_similarity", similarity)
        return response, "semantic_cache"

    employee = hr.get_employee(tenant_id, employee_id) if personal and employee_id else None
    chunks = retrieval.search(tenant_id, embedding)
    text = llm.chat(prompt.build_messages(tenant_id, question, chunks, employee, now))
    answer, cited = parse_model_output(text)

    with telemetry.span("guard.output") as span:
        blocked = guard.violations(answer)
        span.set_attribute("app.guard.blocked", bool(blocked))
    if blocked:
        log.warning("resposta retida tenant=%s fontes=%s motivos=%s", tenant_id, cited, blocked)
        return {"answer": WITHHELD, "sources": []}, "model"

    titles = {c["doc_id"]: c["title"] for c in chunks}
    sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited) if doc_id in titles]
    response = {"answer": answer, "sources": sources}
    if scope:
        cache.put(tenant_id, scope, question, embedding, response)
    return response, "model"


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    try:
        knowledge.upsert_document(tenant_id, body.doc_id, body.title, body.content)
    except guard.Refused as exc:
        log.warning("documento recusado tenant=%s doc_id=%s motivos=%s", tenant_id, body.doc_id, exc.reasons)
        raise HTTPException(status_code=422, detail=f"documento recusado: {exc}") from exc
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
