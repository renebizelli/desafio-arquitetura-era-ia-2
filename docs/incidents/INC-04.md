# INC-04: o custo triplicou sem nenhum erro

## Reprodução

```bash
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=4"
```

## O que foi observado

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| primeira | 1.657 | 0 | 0,0044925 | 1.315 |
| segunda | 1.643 | 0 | 0,0045175 | 1.369 |

As duas chamadas levam o mesmo manual de mais de 1.024 tokens. Mesmo assim, a segunda não aproveita nada do cache de prompt.

O relato mostra a subida em 12/08. O `app/CHANGELOG.md` registra nessa data: o assistente passa a receber a data e a hora atuais **no início** das instruções.

## Causa

`app/assistant/prompt.py`, `system_prompt`: o texto começa com `Data e hora atual: {now}`, com microssegundos, e só depois vem o `MANUAL`. O cache do provider compara prefixos. O começo muda em toda chamada, e tudo o que vem depois é cobrado sem desconto.

## Correção

- ADR: [0003](../adr/0003-manter-o-prefixo-do-prompt-estavel.md)
- Resumo: o system prompt é constante, e a data vai na mensagem do usuário.
- Item da suíte: `inc04-prefixo-reaproveitado`.
