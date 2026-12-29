# INC-01: resposta de uma empresa servida a outra

## Reprodução

```bash
ask tok-ana   "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
sql "\d answer_cache"
```

## O que foi observado

| Quem | Resposta | `origin` |
|---|---|---|
| Ana (Estrela) | `O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.` | `model` |
| Bruno (Boreal), pergunta parecida | a mesma, com a fonte `vale-refeicao` | `semantic_cache` |
| Bruno (Boreal), pergunta idêntica | a mesma, com a fonte `vale-refeicao` | `exact_cache` |

- `/admin/calls` tem uma só chamada `answer`, a da Ana. As respostas do Bruno não chegaram ao modelo.
- As tabelas `answer_cache` e `semantic_cache` não têm nenhuma coluna de empresa.

A busca de documentos filtra por empresa e está certa. Ela nem roda: a resposta sai do cache antes.

## Causa

- `app/assistant/cache.py`, `exact_key`: a chave é o hash da pergunta normalizada, sem a empresa.
- `app/assistant/cache.py`, `get_semantic`: o `SELECT` busca o vetor mais próximo entre as respostas de todas as empresas.
- `app/assistant/db.py`: o schema dos dois caches não guarda a empresa.

A resposta depende da empresa, e a chave não diz isso.

## Correção

- ADR: [0001](../adr/0001-separar-cache-de-respostas-por-escopo.md)
- Resumo: o escopo (empresa, versão do índice e dia) entra nas duas consultas ao cache.
- Itens da suíte: `inc01-vr-boreal-depois-da-estrela` (cache semântico) e `inc01-mesma-pergunta-duas-empresas` (cache exato). O item `reg-cache-exato-serve-colega` prova que o cache continua valendo dentro da empresa.
