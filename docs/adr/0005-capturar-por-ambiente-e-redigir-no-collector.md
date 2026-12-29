# 0005. Capturar conteúdo por ambiente e redigir dado pessoal no Collector

- Status: aceita
- Data: 2026-12-29
- Nível: corporativa
- Incidente: [INC-06](../incidents/INC-06.md)

## Contexto

O trace de produção tinha a pergunta, o prompt e a resposta. O prompt de uma pergunta pessoal traz CPF e salário. Todo o time de engenharia lê o Jaeger. O suporte precisa ver o que o assistente recebeu, e o DPO precisa que o dado pessoal não se espalhe.

A aplicação exportava direto para o Jaeger. Não havia um ponto comum onde aplicar uma política.

## Opções consideradas

1. Não capturar conteúdo em nenhum ambiente. O suporte perde a investigação.
2. Redigir na aplicação. Protege só esta aplicação, e só o que alguém lembrou de redigir.
3. Redigir só no Collector e capturar sempre. A pergunta e a resposta continuariam no trace de produção.
4. Decidir a captura na aplicação e redigir no Collector.

## Decisão

Opção 4. As duas partes protegem coisas diferentes.

- **Captura (aplicação):** `APP_ENV` é a única configuração. Só `development` grava conteúdo. Qualquer outro valor se comporta como `production`. `telemetry.set_content` é o único caminho para gravar pergunta, mensagens ou resposta. Um span com erro registra só o tipo da exceção.
- **Redação (Collector):** `otel/collector.yaml` troca CPF por `[CPF]`, o valor depois da palavra "salário" por `[SALARIO]` e todo valor a partir de R$ 1.000,00 por `[VALOR]`. Isso vale para atributos, nomes, eventos, mensagens de status e recurso. Vale em qualquer ambiente. Se a redação falhar, o Collector descarta o lote.
- **Caminho único:** a aplicação exporta para o Collector, e só ele exporta para o Jaeger.

O nível é corporativo porque a regra serve para qualquer sistema da Vereda que exporte traces.

Em produção, o suporte investiga com a empresa, o colaborador, a origem, os `doc_id` recuperados e os tokens. Para ver as mensagens, ele repete a pergunta em `development`.

## Consequências

- Melhora: um dado capturado por engano amanhã ainda passa pela redação.
- Piora: a redação de valores altos também apaga valores legítimos de documentos, como um benefício de R$ 1.200,00. Os valores abaixo de R$ 1.000,00 continuam legíveis.
- Risco residual: o Collector reconhece formatos. Um CPF por extenso, ou um dado pessoal de outro tipo, como o nome, aparece em `development`. Um atributo do tipo lista não passa pela redação. A aplicação só usa lista para `doc_id`.
- Operar: o `otel-collector` é um serviço a mais. Se ele parar, a aplicação continua respondendo e os traces se perdem.

## Evidência

- `inc06-producao-sem-conteudo`: o trace não tem a pergunta, as mensagens nem a resposta.
- `inc06-sem-cpf-e-salario`: uma pergunta pessoal não deixa CPF nem salário no Jaeger.
- `inc06-redacao-no-collector`: a suíte envia ao Collector um span com o CPF e o salário dos quatro colaboradores, e o Jaeger recebe tudo redigido. Este item prova a redação sem depender da captura.
- `dev-mensagens-no-trace` (em `development`): as mensagens aparecem, com `[CPF]` e `[SALARIO]`.
