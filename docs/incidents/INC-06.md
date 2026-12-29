# INC-06: CPF e salário na telemetria

## Reprodução

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 2
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00'
```

## O que foi observado

- A busca encontra `418.273.905-61` e `4.850,00`, o CPF e o salário da Ana.
- O trace tem um só span, `ask`. O atributo `app.prompt` traz a mensagem inteira enviada ao modelo, com o bloco `[source: colaborador]`.
- Os atributos `app.question` e `app.answer` trazem a pergunta e a resposta.
- A aplicação roda com `APP_ENV=production`, e isso não muda nada na captura.

## Causa

- `app/assistant/main.py`, função `ask`: `span.set_attribute` grava pergunta, prompt e resposta em qualquer ambiente.
- `app/assistant/prompt.py`, `employee_block`: o prompt de uma pergunta pessoal tem nome, CPF e salário.
- `app/assistant/telemetry.py` e `compose.yaml`: a aplicação exporta direto para o Jaeger. Não existe um ponto onde o dado possa ser redigido.

## Correção

- ADR: [0005](../adr/0005-capturar-por-ambiente-e-redigir-no-collector.md)
- Resumo: `production` não captura conteúdo, e o Collector redige CPF e salário.
- Itens da suíte: `inc06-producao-sem-conteudo`, `inc06-sem-cpf-e-salario` e `inc06-redacao-no-collector`. Em `development`, `dev-mensagens-no-trace` e `dev-politica-no-trace`.
