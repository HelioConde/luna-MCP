# Histórico de tarefas — resumo de apresentação

O histórico local atualmente registra a etapa mais recente de cada solicitação (identidade composta pelo repositório e pela issue). A implementação pura em `luna_history_summary.py` prepara contagens e rótulos em português a partir das linhas que o painel já recebe. Não abre banco, não consulta GitHub, não executa ações e não grava dados novos.

| Etapa existente | Interpretação correta |
| --- | --- |
| claimed | Solicitação reservada pela ponte. Não prova que a ação esteja em execução. |
| handled | Processamento retornou um resultado, que pode ser um erro, uma recusa ou uma expiração. |
| reported | A ponte registrou que reportou uma resposta. Não prova êxito da ação, leitura pelo ChatGPT ou entrega nativa. |
| Desconhecida | Etapa ou linha inválida; não interpretar como sucesso. |

O resumo só conta o recorte recebido (até 200 linhas, limite já existente em `recent()`). Não calcula taxa de sucesso, porcentagem de conclusão da fila ou quantidade de tarefas atualmente em execução. Não deduplica pelo número da issue, pois números iguais em repositórios diferentes são possíveis. O resumo não retém data, número, ação ou conteúdo arbitrário de etapa; só retorna contagens e rótulos fixos. Um recorte vazio é diferente de falha de leitura: a futura interface deve exibir indisponibilidade quando a consulta falhar, não inventar uma lista vazia.

Sete testes usam exclusivamente linhas fictícias. Este incremento prepara a apresentação sem alterar o painel (há uma PR de comunicação existente que também modifica o painel), a fila, a revogação ou os controles. Integração visual e validação real ainda pendentes.
