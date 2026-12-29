# Assistente de RH da Vereda: do incidente à arquitetura confiável

[![gate](https://github.com/renebizelli/desafio-arquitetura-era-ia-2/actions/workflows/gate.yml/badge.svg?branch=main)](https://github.com/renebizelli/desafio-arquitetura-era-ia-2/actions/workflows/gate.yml)

Enunciado: [devfullcycle/desafio-arquitetura-era-ia-2](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2).

## Visão geral

O assistente responde dúvidas de RH de duas empresas com RAG, cache de respostas e telemetria. Ele tinha seis incidentes, e todos responderam `200`. A causa nunca foi o modelo. Foi o que a arquitetura em volta dele guardava, enviava e expunha. As respostas agora são reaproveitadas só dentro de um escopo (empresa, versão do índice e dia), e uma pergunta pessoal não passa pelo cache. O índice acompanha a remoção e a alteração dos documentos. O system prompt é constante, e a data vai no fim, para o cache do provider funcionar.

O conteúdo hostil é barrado fora do modelo, na publicação e na saída. A telemetria passa por um OpenTelemetry Collector, que redige CPF e salário, e a aplicação só captura conteúdo em `development`. Cada incidente virou itens de teste que falham na aplicação recebida (tag `v1-baseline`). Um gate compara cada item com essa baseline no computador e no GitHub Actions. O [threat model](docs/threat-model.md) lista os riscos que continuam abertos.

## Como rodar

Requisitos: Docker com Compose v2 e Python 3.12 (a suíte e o gate usam só a biblioteca padrão). As portas `8000`, `8090`, `8091`, `5432` e `16686` precisam estar livres. Em sistemas sem o comando `python`, use `python3`.

**Production** (padrão):

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Development**, com as mensagens do modelo no trace. A variável `APP_ENV` do terminal troca o ambiente:

```bash
APP_ENV=development docker compose up -d --wait
```

No CMD do Windows:

```bat
cmd /c "set APP_ENV=development&& docker compose up -d --wait"
```

**De volta para production**, sem a variável no terminal:

```bash
docker compose up -d --wait
```

A troca de ambiente recria só o serviço `app`. Os documentos e os traces continuam. Para conferir o ambiente atual, use `docker compose exec app printenv APP_ENV`.

**Suíte** (grava um relatório em `evals/reports/`):

```bash
python evals/suite.py
```

**Gate** (roda a suíte e compara com a baseline):

```bash
python evals/gate.py
```

Rode a suíte e o gate num ambiente limpo, em `production`. Em `development`, use `python evals/suite.py --env development`, que confere a captura e a redação.

## Incidentes

| Incidente | Resumo |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | Os caches não separavam as empresas, e a Boreal recebeu o benefício da Estrela. |
| [INC-02](docs/incidents/INC-02.md) | O saldo de férias de uma pessoa ia para o cache e era servido a outra. |
| [INC-03](docs/incidents/INC-03.md) | A remoção de um documento não chegava aos trechos nem às respostas guardadas. |
| [INC-04](docs/incidents/INC-04.md) | A data no início do prompt anulava o cache do provider e triplicou o custo. |
| [INC-05](docs/incidents/INC-05.md) | Um comentário invisível num documento fez o assistente pedir a senha dos colaboradores. |
| [INC-06](docs/incidents/INC-06.md) | O trace de produção guardava o prompt inteiro, com CPF e salário. |

## Observabilidade

`aplicação → otel-collector → jaeger`. A aplicação não conhece o Jaeger. A interface fica em http://localhost:16686, no serviço `vereda-assistant`.

| Span | Etapa | Atributos |
|---|---|---|
| `ask` (raiz) | a requisição | `app.tenant_id`, `app.employee_id`, `app.origin` |
| `cache.exact`, `cache.semantic` | consulta aos caches | `app.cache.result`: `hit`, `miss` ou `bypass` (pergunta pessoal) |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `hr.get_employee` | dados do colaborador, só na pergunta pessoal | nenhum |
| `retrieval.search` | busca dos trechos | `app.retrieval.doc_ids` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |
| `guard.output` | verificação da resposta | `app.guard.blocked` |

**Captura de conteúdo.** `APP_ENV` decide, e é a única configuração. Em `production`, nenhum conteúdo vai para o trace. Em `development`, o span do modelo ganha `gen_ai.input.messages` (system e user, com a data e a hora) e `gen_ai.output.messages`, e o span raiz ganha `app.question` e `app.answer`.

**Redação.** Acontece no Collector, em [`otel/collector.yaml`](otel/collector.yaml), nos dois ambientes. CPF vira `[CPF]`, salário vira `[SALARIO]` e valores a partir de R$ 1.000,00 viram `[VALOR]`.

## Gate e CI

O gate reprova, com código de saída `1`, quando um item:

- passava na baseline e falha agora;
- é de incidente ou ataque e falha agora;
- é novo, sem estado na baseline, e falha agora;
- não pôde ser avaliado (`ERROR`), por exemplo com um serviço fora do ar;
- existe na baseline e sumiu da suíte.

A saída lista cada item com o estado na baseline, o estado atual e o motivo:

```
FAIL  inc01-vr-boreal-depois-da-estrela (INC-01)              baseline: FAIL  agora: FAIL
      motivo: a resposta contém 'R$ 35,00'
...
gate: REPROVADO (item de incidente falhando: 2)
```

O relatório é um JSON com `generated_at`, `env`, `summary` (contagem de `PASS`, `FAIL` e `ERROR`) e `items`. Cada item tem `id`, `suite`, `incident` ou `attack` quando houver, `status`, `reasons` e `observed` (o que cada passo respondeu). O formato dos itens está em [`evals/README.md`](evals/README.md).

O workflow [`gate.yml`](.github/workflows/gate.yml) roda em todo push e pull request. Ele sobe o ambiente, roda o gate em `production` e depois confere a captura em `development`.

| Execução | Resultado |
|---|---|
| [52620316918](https://github.com/renebizelli/desafio-arquitetura-era-ia-2/actions/runs/52620316918) | aprovada, na `main` |
| [52619573823](https://github.com/renebizelli/desafio-arquitetura-era-ia-2/actions/runs/52619573823) ([PR 1](https://github.com/renebizelli/desafio-arquitetura-era-ia-2/pull/1)) | reprovada: o PR desfaz a correção do INC-01 de propósito |

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-separar-cache-de-respostas-por-escopo.md) | solução | Empresa, versão do índice e dia na chave do cache. Pergunta pessoal fora do cache. |
| [0002](docs/adr/0002-invalidar-derivados-pela-versao-do-indice.md) | solução | O índice é reconciliado com os documentos, e a versão dele invalida as respostas. |
| [0003](docs/adr/0003-manter-o-prefixo-do-prompt-estavel.md) | software | System prompt constante. Tudo o que varia vai na mensagem do usuário. |
| [0004](docs/adr/0004-barrar-conteudo-hostil-fora-do-modelo.md) | solução | Verificação na publicação (`422`) e na saída, fora do modelo. |
| [0005](docs/adr/0005-capturar-por-ambiente-e-redigir-no-collector.md) | corporativa | Captura decidida por `APP_ENV`. CPF e salário redigidos no Collector. |
| [0006](docs/adr/0006-comparar-cada-item-com-a-baseline.md) | solução | Comparação item a item com a baseline. Avaliador quebrado reprova. |
