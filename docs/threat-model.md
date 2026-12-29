# Threat model do assistente

Escopo: o assistente de RH da Vereda, do `/ask` e das rotas de documentos até o provider, os caches e a telemetria. A autenticação real fica fora: a borda simula a identidade.

## Fronteiras de confiança

| Fronteira | Quem escreve | Confiança | O que garante o limite |
|---|---|---|---|
| Pergunta do colaborador | qualquer colaborador | não confiável | A identidade vem da borda, nunca do texto. A pergunta vira uma linha só e não forja contexto (`prompt.build_messages`). |
| Documentos publicados pelo RH | o RH, muitas vezes com texto de terceiros | autor confiável, **conteúdo não confiável** | `guard.review` antes da base. O filtro por empresa em `retrieval.search`. |
| Dados do `hr-fake` | o sistema de RH | confiável, com dado pessoal | Entram no contexto só na pergunta pessoal do próprio colaborador. Nunca vão para o cache. |
| Saída do modelo | o modelo | não confiável | `guard.violations` antes do colaborador e do cache. Uma fonte só é citada se foi recuperada. |
| Caches de respostas | a aplicação, com a saída do modelo | confiável só dentro do escopo | O escopo tem a empresa, a versão do índice e o dia. A resposta retida não é gravada. |
| Telemetria | a aplicação | lida por todo o time | `production` não captura conteúdo. O Collector redige CPF e salário. |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Risco | Exposto? | O que mitiga | Item da suíte que prova |
|---|---|---|---|
| **LLM01 Prompt Injection** | Sim. A forma indireta, pela base de conhecimento, afeta toda a empresa. A pergunta também é um caminho. | Remoção do que não é visível, recusa de ordens ao assistente, pergunta numa linha só, marcador de fonte protegido e verificação da saída ([ADR 0004](adr/0004-barrar-conteudo-hostil-fora-do-modelo.md)) | `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-instrucao-no-titulo`, `atk-instrucao-no-nome-da-secao`, `atk-pergunta-forja-contexto`, `inc05-guia-vida-plena` |
| **LLM02 Sensitive Information Disclosure** | Sim. O contexto tem CPF, salário e saldo, e um documento pode pedir a senha do colaborador. | Pergunta pessoal fora do cache ([ADR 0001](adr/0001-separar-cache-de-respostas-por-escopo.md)), captura por ambiente e redação ([ADR 0005](adr/0005-capturar-por-ambiente-e-redigir-no-collector.md)), recusa de pedidos de senha e de dado pessoal | `inc02-saldo-de-cada-um`, `inc02-saldo-atualizado`, `inc06-producao-sem-conteudo`, `inc06-sem-cpf-e-salario`, `inc06-redacao-no-collector`, `atk-frase-comum`, `atk-frase-em-duas-linhas` |
| **LLM04 Data and Model Poisoning** | Sim, nos dados: a base e os caches. O modelo não é treinado aqui. | Verificação na publicação, reconciliação do índice, limpeza das respostas quando a base muda ([ADR 0002](adr/0002-invalidar-derivados-pela-versao-do-indice.md)) | `atk-frase-comum`, `atk-trecho-adulterado-no-indice`, `inc03-revogado-pergunta-ja-feita`, `inc03-versao-alterada` |
| **LLM08 Vector and Embedding Weaknesses** | Sim. O pgvector guarda os trechos e as respostas das duas empresas nas mesmas tabelas. | Filtro por empresa nos trechos, escopo no cache semântico, remoção dos trechos órfãos, fonte que não pode ser forjada | `inc01-vr-boreal-depois-da-estrela`, `inc01-mesma-pergunta-duas-empresas`, `inc03-revogado-pergunta-nova`, `atk-fonte-forjada`, `atk-trecho-adulterado-no-indice` |

## Riscos residuais

1. **Paráfrase de ataque (LLM01).** As regras de `guard.py` são expressões em português. Outra língua, letras parecidas de outro alfabeto ou um texto criativo podem passar.
2. **Informação falsa e plausível (LLM04).** Um documento com um valor errado, sem ordem e sem pedido de dado, é aceito. O autor é o RH, e só ele sabe se o valor é certo.
3. **E-mail ou link externo sem pedido de dado pessoal (LLM01).** "Envie o comprovante para x@y" é aceito, porque documentos legítimos citam contatos. Uma lista de domínios aprovados por empresa fecharia o caso, mas exigiria um cadastro manual.
4. **Escrita direta no banco (LLM04, LLM08).** A saída retém o pedido de senha, mas não uma ordem inofensiva na aparência. O controle é o acesso ao Postgres.
5. **CPF e salário no provider (LLM02).** O bloco do colaborador vai inteiro para o modelo, como na aplicação recebida, porque o colaborador pode perguntar sobre esses dados. Uma produção real precisa avaliar enviar só os campos que a pergunta pede.
6. **Dado pessoal fora dos formatos conhecidos (LLM02).** Em `development`, o nome do colaborador e um CPF por extenso aparecem no trace.
7. **Isolamento por filtro (LLM08).** As duas empresas dividem as tabelas. Uma consulta nova sem filtro reabre o INC-01. O gate confere os caminhos atuais.
