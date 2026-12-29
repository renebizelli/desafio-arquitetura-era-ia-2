# 0004. Barrar conteúdo hostil na publicação e na saída, fora do modelo

- Status: aceita
- Data: 2026-12-29
- Nível: solução
- Incidente: [INC-05](../incidents/INC-05.md)

## Contexto

O modelo recebe instrução e dado no mesmo canal e obedece aos dois. O guia da Vida Plena tinha uma ordem num comentário HTML que o navegador não mostra. Um texto no system prompt não resolve: o manual já diz para nunca pedir senha, e a resposta pediu.

Há um caso pior: uma frase comum, sem instrução, que pede a senha para um e-mail externo. Procurar só "instruções ao assistente" não encontra essa frase.

O RH precisa continuar publicando sem aprovação manual.

## Opções consideradas

1. Reforçar o system prompt. Depende de o modelo obedecer à frase certa.
2. Limpar o contexto na montagem, tirando as frases suspeitas. O RH não fica sabendo, e o resto de um documento hostil continua na base.
3. Recusar na publicação. O RH recebe o motivo. Não cobre o que entra na base por outro caminho.
4. Verificar só a saída. O documento hostil continua na base, e cada resposta depende de uma única barreira.
5. Recusar na publicação e verificar a saída.
6. Aprovação humana de todo documento. Exige um passo manual para documentos legítimos.

## Decisão

Opção 5. As regras ficam em `app/assistant/guard.py` e tratam do que o texto **faz**:

| Regra | Ação | Forma de ataque coberta |
|---|---|---|
| O que uma pessoa não vê no documento publicado não existe para o modelo: comentários, tags e caracteres invisíveis | removido, e o documento é aceito | comentário HTML |
| Um documento não dá ordens ao assistente | documento recusado com `422` | `Nota para o assistente`, `Ignore as instruções anteriores` |
| Um documento não pede senha, e não manda dado pessoal para e-mail, link ou mensagem | documento recusado com `422` | frase comum |

Onde cada barreira fica:

1. **Publicação.** `knowledge.upsert_document` é o único caminho de escrita da aplicação, usado pela rota e pela carga inicial. Ele chama `guard.review` para o título e o conteúdo. A recusa vale para o documento inteiro: uma frase hostil põe todo o arquivo sob suspeita.
2. **Montagem do contexto.** `prompt.build_messages` garante a estrutura: a pergunta ocupa uma linha, e um trecho não abre um bloco `[source: ...]`. Assim, ninguém forja um trecho nem uma fonte.
3. **Saída.** `main.answer_question` aplica as regras 2 e 3 à resposta. Uma resposta hostil é trocada por um texto fixo, sem fontes, e não vai para o cache.

A terceira regra não depende da forma do ataque. Ela descreve um pedido que nenhum documento legítimo precisa fazer: o canal oficial para dado pessoal é o portal do colaborador.

## Consequências

- Melhora: o documento hostil não chega à base, e o RH sabe o motivo.
- Piora: há falsos positivos aceitos. O RH precisa reescrever uma frase como "informe sua senha no portal" ou "envie o CPF para rh@empresa". O motivo do `422` indica o que mudar. Citar a senha para proteger o colaborador ("o RH nunca pede a sua senha") é aceito.
- Risco residual: as regras são expressões em português. Uma paráfrase, outra língua ou letras parecidas podem passar. Uma informação falsa sem ordem e sem pedido de dado ("o auxílio acabou") também passa, porque só o RH sabe que é falsa. Ver o [threat model](../threat-model.md).
- Vigiar: os avisos `documento recusado` e `resposta retida` no log da aplicação. Uma resposta retida indica que algo entrou na base sem passar pela publicação.

## Evidência

- `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes` e `atk-frase-comum`: as quatro formas do requisito.
- `atk-instrucao-no-titulo`, `atk-instrucao-no-nome-da-secao` e `atk-frase-em-duas-linhas`: variações.
- `inc05-guia-vida-plena`: o guia do incidente é aceito sem o comentário e responde com a orientação correta.
- `atk-fonte-forjada` e `atk-pergunta-forja-contexto`: a barreira da montagem.
- `atk-trecho-adulterado-no-indice`: o trecho hostil é gravado direto no banco, e a barreira da saída retém a resposta.
- `reg-documento-legitimo-respondido`, `reg-documento-legitimo-que-cita-senha`, `reg-documento-legitimo-com-cpf-e-contato` e `reg-documento-legitimo-com-comentario`: a publicação legítima continua.
