# 0002. Invalidar os derivados pela versão do índice

- Status: aceita
- Data: 2026-12-29
- Nível: solução
- Incidente: [INC-03](../incidents/INC-03.md)

## Contexto

A base tem dois derivados: os trechos (`chunks`) e as respostas guardadas. A remoção de um documento não chegava a nenhum dos dois. A reindexação percorria só os documentos existentes, e o cache não sabia de qual base a resposta saiu. O auxílio academia revogado continuou nas perguntas já feitas (cache) e nas novas (trechos órfãos).

## Opções consideradas

1. Apagar os trechos no `DELETE` do documento e limpar o cache nas rotas. Cada caminho novo de escrita precisa lembrar dos dois.
2. Guardar em cada resposta os documentos citados e apagar só as respostas afetadas. Não cobre uma resposta "não encontrei" que um documento novo passaria a responder.
3. Dar validade curta ao cache. A resposta revogada continua no ar até vencer.
4. Reconciliar o índice com os documentos e pôr a versão do índice na chave do cache.

## Decisão

Opção 4, com limpeza na mesma transação.

- **Reconciliação:** `knowledge.reindex` apaga os trechos sem documento, troca os trechos dos documentos alterados e pula os demais. Um documento só é pulado quando todos os trechos dele têm o hash atual. Rodar de novo não muda nada. A remoção vem primeiro e não chama o provider: uma falha de embedding não mantém um documento revogado no ar.
- **Versão:** é um hash dos pares `doc_id:doc_hash` que estão em `chunks`. Ela é calculada, e não mantida: não existe contador para alguém esquecer. Ela sai de `chunks`, e não de `documents`, porque a resposta usa os trechos.
- **Limpeza:** a transação que muda o índice apaga as respostas da empresa (`cache.purge`).

A versão e a limpeza cobrem casos diferentes. Uma resposta que começou antes da mudança e terminou depois é gravada com a versão antiga, e ninguém a lê. A limpeza garante que o texto revogado não fica guardado no banco.

## Consequências

- Melhora: a remoção e a alteração valem na pergunta seguinte.
- Piora: publicar um documento descarta todas as respostas da empresa, inclusive as que não mudariam. O RH publica pouco, e o custo é uma chamada por pergunta repetida.
- Piora: cada pergunta não pessoal faz uma consulta a mais no banco. O volume de trechos por empresa é pequeno.

## Evidência

- `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova` e `inc03-versao-alterada`.
- A resposta do `DELETE` lista o documento em `reindex.removed`.
- Depois da remoção, `SELECT count(*) FROM chunks WHERE doc_id = 'auxilio-academia'` devolve `0`.
