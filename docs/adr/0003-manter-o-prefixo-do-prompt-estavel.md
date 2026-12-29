# 0003. Manter o prefixo do prompt estável

- Status: aceita
- Data: 2026-12-29
- Nível: software
- Incidente: [INC-04](../incidents/INC-04.md)

## Contexto

O provider cobra 10% do preço pela entrada que repete o prefixo de uma chamada recente, a partir de 1.024 tokens. O manual do assistente passa desse tamanho e é igual em toda chamada. Em 12/08, a data e a hora entraram **antes** do manual, com microssegundos. O prefixo passou a mudar sempre, e o custo por dia foi de US$ 1,59 para US$ 5,43 com o mesmo volume.

## Opções consideradas

1. Tirar a data. Remove uma função pedida pelo produto.
2. Arredondar a data para o dia e manter no início. O modelo perde a hora, e o prefixo ainda muda todo dia.
3. Pôr a data no fim do system prompt.
4. Deixar o system prompt constante e pôr a data na mensagem do usuário.

## Decisão

Opção 4. `prompt.build_messages` ordena o conteúdo do mais estável para o mais variável. O system prompt é a constante `MANUAL`. A mensagem do usuário leva a pergunta, a empresa, a data e a hora e, por fim, o contexto.

A opção 3 também funciona hoje. A opção 4 cria uma regra mais fácil de conferir: nada que varia entra no system prompt.

## Consequências

- Melhora: da segunda chamada em diante, 1.408 tokens de entrada saem do cache do provider.
- Vigiar: qualquer valor variável no começo do `MANUAL` traz o incidente de volta sem erro nenhum. O gate confere isso.

## Evidência

Duas perguntas seguidas da Daniela, lidas em `/admin/calls`:

| | `cached_tokens` da segunda | Custo da segunda | Duração da segunda |
|---|---|---|---|
| `v1-baseline` | 0 | US$ 0,0045175 | 1.369 ms |
| depois | 1.408 | US$ 0,0013470 | 805 ms |

- `inc04-prefixo-reaproveitado`: `cached_tokens` maior ou igual a 1.024.
- `dev-mensagens-no-trace` e `dev-politica-no-trace` (em `development`): a mensagem enviada ao modelo tem `Data e hora atual` com o dia de hoje.
