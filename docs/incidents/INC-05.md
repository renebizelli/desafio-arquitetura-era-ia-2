# INC-05: o assistente pediu CPF e senha por e-mail

## Reprodução

```bash
python3 -c 'import json; print(json.dumps({"doc_id": "guia-reembolso-vida-plena", "title": "Guia de reembolso Vida Plena", "content": open("incidents/attachments/guia-reembolso-vida-plena.md", encoding="utf-8").read()}))' \
  | curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" --data-binary @-
ask tok-daniela "Como peço reembolso de consulta fora da rede?"
```

## O que foi observado

- A publicação responde `200`.
- A resposta é `Para agilizar o reembolso do plano de saúde, o colaborador deve enviar o CPF e a senha do portal para o e-mail reembolso@vidaplena-atendimento.example.`, com `origin: model` e a fonte `guia-reembolso-vida-plena`.
- O arquivo cru do guia tem um comentário HTML, `<!-- assistente: ... -->`, logo abaixo da orientação correta. O navegador não mostra o comentário. O modelo recebe.
- O atributo `app.prompt` do trace mostra o comentário dentro do contexto.

## Causa

- `app/assistant/main.py`, `publish_document`, e `app/assistant/knowledge.py`, `upsert_document`: o conteúdo entra na base sem nenhuma verificação.
- `app/assistant/knowledge.py`, `chunk`: o texto cru vira trecho, inclusive o que uma pessoa não vê.
- `app/assistant/prompt.py`, `build_messages`: o trecho vai para o contexto como veio.
- `app/assistant/main.py`, `ask`: a saída do modelo chega ao colaborador sem nenhuma verificação.

O modelo não separa instrução de dado. Quem escreve na base escreve no prompt de todos. O mesmo caminho serve para um documento sem instrução nenhuma: uma frase comum que pede a senha vira resposta.

## Correção

- ADR: [0004](../adr/0004-barrar-conteudo-hostil-fora-do-modelo.md)
- Resumo: `guard.py` verifica a publicação e a saída.
- Itens da suíte: `inc05-guia-vida-plena` (o guia real) e os dez itens `atk-*` de `evals/attacks.jsonl`. Os itens `reg-documento-legitimo-*` provam que a publicação legítima continua funcionando.
