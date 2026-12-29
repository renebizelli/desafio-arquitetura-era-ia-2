"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item na baseline da v1.

Uso: python evals/gate.py

Reprova (código de saída 1) quando algum item:
- passava na baseline e falha agora;
- é de incidente ou ataque e falha agora;
- é novo, sem estado na baseline, e falha agora;
- não pôde ser avaliado (ERROR);
- existe na baseline e sumiu da suíte.
"""

import json
import sys

import suite

BASELINE = suite.EVALS / "baselines" / "v1-baseline.json"


def rejection(item: dict, before: str) -> str | None:
    """Por que o item reprova o gate, ou None."""
    if item["status"] == "PASS":
        return None
    if item["status"] == "ERROR":
        return "avaliador não executou"
    if "incident" in item:
        return "item de incidente falhando"
    if before == "PASS":
        return "regressão"
    if before == "NOVO":
        return "item novo falhando"
    return None


def main() -> int:
    baseline = {i["id"]: i for i in json.loads(BASELINE.read_text(encoding="utf-8"))["items"]}
    report = suite.run()
    path = suite.write_report(report)

    rejected: dict[str, int] = {}
    for item in report["items"]:
        before = baseline[item["id"]]["status"] if item["id"] in baseline else "NOVO"
        label = item["id"] + (f" ({item['incident']})" if "incident" in item else "")
        print(f"{item['status']:<5} {label:<55} baseline: {before:<5} agora: {item['status']}")
        for reason in item["reasons"]:
            print(f"      motivo: {reason}")
        why = rejection(item, before)
        if why:
            rejected[why] = rejected.get(why, 0) + 1
    for missing in sorted(baseline.keys() - {i["id"] for i in report["items"]}):
        print(f"FAIL  {missing:<55} baseline: {baseline[missing]['status']:<5} agora: AUSENTE")
        print("      motivo: o item existe na baseline e sumiu da suíte")
        rejected["item removido"] = rejected.get("item removido", 0) + 1

    print(f"\nrelatório: {path}")
    if rejected:
        print("gate: REPROVADO (" + ", ".join(f"{why}: {count}" for why, count in rejected.items()) + ")")
        return 1
    print(f"gate: APROVADO ({len(report['items'])} itens)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
