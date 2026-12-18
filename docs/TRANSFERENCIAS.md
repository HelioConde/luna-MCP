# Transferências — cobertura de regressão

Este incremento acrescenta testes de regressão ao protocolo de transferência já existente. Não modifica o protocolo, a autorização individual, as permissões, o limite de 1 MiB, o acesso ao computador nem o destino dos arquivos. Os testes usam somente conteúdo fictício em diretórios temporários do executor de CI.

| Cenário sintético | Resultado esperado |
| --- | --- |
| Cancelar após o primeiro bloco | Remover os artefatos parciais, invalidar a oferta anterior e impedir a escrita no destino. |
| Repetir ou saltar um bloco, trocar total ou hash | Rejeitar; preservar o progresso anterior. |
| Corromper o último bloco | Recusar a publicação; aceitar a nova tentativa apenas com os bytes que correspondem ao SHA-256 declarado no primeiro bloco. |
| Repetir a entrega concluída | Rejeitar sem substituir o arquivo. |
| Outro arquivo aparece no destino entre blocos ou no momento da publicação | Preservar o arquivo existente e não declarar conclusão. |
| Revogação durante a validação final | Impedir a publicação, sem resíduo temporário. |
| Parada de emergência durante recebimento | Bloquear a continuação. |

A execução do CI em Windows e Linux demonstra apenas o comportamento desses cenários sob as condições de teste. Não demonstra entrega nativa no ChatGPT, funcionamento do transporte remoto, transferência de um arquivo real do usuário ou ausência de todas as condições de corrida. O envio e recebimento reais, com autorização separada para origem e destino, ainda exigem validação específica. A integridade SHA-256 confirma igualdade dos bytes, não a segurança do conteúdo de um arquivo.
