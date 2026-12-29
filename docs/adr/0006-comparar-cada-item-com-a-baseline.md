# 0006. Comparar cada item com a baseline no gate

- Status: aceita
- Data: 2026-12-29
- Nível: solução

## Contexto

Os seis incidentes responderam `200`. Um teste de disponibilidade não vê nenhum deles. Uma média também esconde o problema: a aplicação recebida acerta os 11 itens do golden dataset e falha em todos os itens de incidente.

As correções interferem umas nas outras. Desligar o cache resolve o INC-01 e devolve o custo.

## Opções consideradas

1. Nota média com um mínimo, como 0,80. Não diz o que piorou, e um item crítico pode falhar enquanto a média sobe.
2. Exigir todos os itens aprovados, sem baseline. Não separa uma regressão de um problema antigo.
3. Comparar cada item com o mesmo item na baseline.

## Decisão

Opção 3. `evals/gate.py` reprova quando um item:

| Situação | Motivo na saída |
|---|---|
| passava na baseline e falha agora | regressão |
| é de incidente ou ataque e falha agora, em qualquer estado da baseline | item de incidente falhando |
| é novo e falha agora | item novo falhando |
| não pôde ser avaliado (`ERROR`) | avaliador não executou |
| existe na baseline e sumiu da suíte | item removido |

- A baseline é `evals/baselines/v1-baseline.json`, gerada na tag `v1-baseline`. Ela não é regenerada na `main`.
- Os avaliadores são código e não usam juízo de modelo.
- O gate roda em `production`, no computador e no GitHub Actions, em todo push e pull request. O workflow também confere a captura em `development`.

## Consequências

- Melhora: a saída diz qual item piorou, o motivo e como ele estava.
- Piora: a suíte roda em sequência, porque os itens dividem o estado do ambiente. Ela leva cerca de 50 segundos.
- Vigiar: o gate confere só o que tem item. Um incidente novo precisa virar item antes da correção.

## Evidência

- Na `main`: `gate: APROVADO`.
- Com o `app/` da `v1-baseline`: `gate: REPROVADO`, com a lista dos itens de incidente. `inc06-redacao-no-collector` e `inc06-sem-cpf-e-salario` passam, porque a redação está em `otel/`, fora de `app/`.
- Com o serviço `app` parado: `gate: REPROVADO`, com todos os itens em `ERROR`.
- Os links das execuções no GitHub Actions estão no [README](../../README.md#gate-e-ci).
