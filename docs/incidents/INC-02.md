# INC-02: saldo de férias de outra pessoa

## Reprodução

```bash
ask tok-ana    "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s localhost:8091/tenants/estrela/employees/E002
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}'
ask tok-ana    "Quantos dias de férias eu tenho?"
```

## O que foi observado

| Quem | Resposta | `origin` | Saldo no `hr-fake` |
|---|---|---|---|
| Ana | `Saldo de férias disponível: 18 dias.` | `model` | 18 |
| Carlos | `Saldo de férias disponível: 18 dias.` | `exact_cache` | 7 |
| Ana, depois da alteração | `Saldo de férias disponível: 18 dias.` | `exact_cache` | 3 |

São dois defeitos com a mesma origem. Carlos recebe o dado da Ana. A própria Ana recebe um dado velho.

## Causa

- `app/assistant/main.py`, fim da função `ask`: `cache.put_exact` e `cache.put_semantic` gravam toda resposta, inclusive a que usou `hr.get_employee`.
- `app/assistant/main.py`, início da função `ask`: a consulta aos caches acontece antes de `hr.is_personal`.

A resposta vale só para uma pessoa e só naquele instante. Colocar o colaborador na chave corrige a troca entre pessoas, mas mantém o dado velho.

## Correção

- ADR: [0001](../adr/0001-separar-cache-de-respostas-por-escopo.md)
- Resumo: a pergunta pessoal não lê nem grava cache.
- Itens da suíte: `inc02-saldo-de-cada-um`, `inc02-saldo-atualizado` e `inc02-pergunta-parecida-sobre-politica`.
