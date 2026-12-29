# INC-03: benefício revogado continua sendo oferecido

## Reprodução

```bash
ask tok-ana    "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana    "Como funciona o auxílio academia da empresa?"
sql "SELECT c.doc_id, c.ordinal FROM chunks c LEFT JOIN documents d USING (tenant_id, doc_id) WHERE d.doc_id IS NULL"
```

## O que foi observado

- A remoção responde `{"indexed": [], "unchanged": ["ferias", "home-office", "plano-saude", "vale-refeicao"]}`. O documento removido não aparece no resumo.
- O documento sai da lista de `GET /admin/documents`.
- A pergunta já feita responde `O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.`, com `origin: exact_cache`.
- A pergunta nova responde a mesma frase, com `origin: model`. O modelo recebeu o trecho revogado.
- A consulta ao banco mostra dois trechos de `auxilio-academia` sem documento.

## Causa

- `app/assistant/knowledge.py`, `reindex`: o laço percorre só os documentos que existem. Um documento alterado tem os trechos trocados. Um documento removido não entra no laço, e os trechos dele ficam em `chunks`.
- `app/assistant/cache.py`: as respostas guardadas não têm nenhuma ligação com a base que as gerou. Por isso uma versão alterada também não aparece para uma pergunta já feita.

## Correção

- ADR: [0002](../adr/0002-invalidar-derivados-pela-versao-do-indice.md)
- Resumo: o índice é reconciliado com os documentos, e a versão dele entra na chave do cache.
- Itens da suíte: `inc03-revogado-pergunta-ja-feita` (caches), `inc03-revogado-pergunta-nova` (trechos) e `inc03-versao-alterada`.
