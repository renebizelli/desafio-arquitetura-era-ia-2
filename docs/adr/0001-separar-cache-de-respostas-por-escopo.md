# 0001. Separar o cache de respostas por escopo e não guardar respostas pessoais

- Status: aceita
- Data: 2026-12-29
- Nível: solução
- Incidentes: [INC-01](../incidents/INC-01.md), [INC-02](../incidents/INC-02.md)

## Contexto

A chave dos dois caches era só a pergunta. No INC-01, o Bruno (Boreal) recebeu do cache semântico o vale-refeição da Estrela. No INC-02, o Carlos recebeu do cache exato o saldo da Ana, e a Ana recebeu um saldo velho dela mesma.

Uma resposta depende de quatro coisas além da pergunta: a empresa, o conteúdo da base dessa empresa, o dia (o modelo recebe a data desde 12/08) e, nas perguntas pessoais, o cadastro do colaborador naquele instante.

O cache não pode sair. Uma chamada ao modelo custa cerca de US$ 0,0045 sem o cache do provider, e uma resposta guardada não custa nenhuma chamada de chat.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e devolve o custo.
2. Pôr a empresa e o colaborador na chave. Resolve a troca entre pessoas. O saldo continua velho, e a pergunta sobre política deixa de ser compartilhada entre colegas.
3. Pôr a empresa, a versão do índice e o dia na chave, e deixar as perguntas pessoais fora do cache.
4. Opção 3, com as respostas pessoais guardadas por pouco tempo. O saldo ainda fica errado durante esse tempo.

## Decisão

Opção 3.

- **Escopo:** `empresa | versão do índice | dia` (`cache.current_scope`). O cache exato põe o escopo no hash da chave. O cache semântico filtra pelo escopo antes de comparar vetores. A versão do índice é assunto do [ADR 0002](0002-invalidar-derivados-pela-versao-do-indice.md).
- **Pergunta pessoal:** não lê nem grava cache (`main.answer_question`). A leitura também sai porque o embedding de `Quantos dias de férias eu tenho?` é igual ao de `Quantos dias de férias tenho?`, que é uma pergunta sobre política.
- **Falha da detecção:** os dados do colaborador só entram no contexto quando `hr.is_personal` é verdadeiro. Se a detecção não reconhece uma pergunta pessoal, a resposta sai sem dado pessoal, e guardar essa resposta não expõe ninguém.
- **Resposta retida pela defesa** ([ADR 0004](0004-barrar-conteudo-hostil-fora-do-modelo.md)): não é guardada.

## Consequências

- Melhora: colegas da mesma empresa continuam dividindo as respostas sobre política.
- Piora: toda pergunta pessoal chama o modelo. Uma pergunta sobre política com "meu" ou "minha" também chama.
- Piora: cada pergunta é gerada de novo uma vez por dia. Uma resposta que depende da hora ainda pode ficar velha dentro do mesmo dia.
- Vigiar: o escopo não tem o modelo nem o system prompt. Quem mudar um deles precisa limpar os caches no deploy.

## Evidência

- `inc01-vr-boreal-depois-da-estrela` e `inc01-mesma-pergunta-duas-empresas`: a Boreal não recebe o valor nem a fonte da Estrela.
- `inc02-saldo-de-cada-um`, `inc02-saldo-atualizado` e `inc02-pergunta-parecida-sobre-politica`.
- `reg-cache-exato-serve-colega` e `reg-cache-semantico-serve-colega`: `origin` de cache e nenhuma chamada `answer` nova em `/admin/calls`.
- No trace de uma pergunta pessoal, `cache.exact` e `cache.semantic` têm `app.cache.result = bypass`.
- O escopo aparece no banco: `docker compose exec postgres psql -U vereda -d vereda -c "SELECT scope, question FROM semantic_cache"`.
