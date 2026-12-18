# Interação por voz — proposta para a LUNA

Estado: especificação de produto com componentes isolados de interpretação textual, modelagem de estados, preparação de texto de saída e contagem simulada de fragmentos, ainda sem integração de áudio nem validação no Windows. Este documento não concede acesso ao microfone, ao computador, a serviços externos ou a dados biométricos. A implementação de cada capacidade de execução ou captura exige autorização humana específica.

## Experiência pretendida

A Luna deve conversar em português do Brasil quando chamada pelo usuário, sem responder a conversas de fundo. A interface deve mostrar o estado real da sessão: desativada, aguardando chamada, ouvindo, processando, respondendo ou indisponível. Não mostrar "conectada" quando a comunicação com o ChatGPT não estiver confirmada.

Exemplos de interação (ilustrativos):

- "Luna, como está a conexão?" → resposta verbal a partir do estado já disponível no painel.
- "Luna, qual foi o último resultado?" → resposta baseada apenas no resultado que o usuário pode consultar.
- "Luna, pare." → cancelar a interação por voz. A parada de emergência existente permanece independente e prioritária.

Reconhecer a palavra de ativação, transcrever a fala e reconhecer a identidade do locutor são funções distintas. Detectar "Luna" não prova identidade; uma voz parecida ou gravada não deve desbloquear permissões. Uma possível identificação do usuário por voz é etapa separada, sujeita a autorização explícita, revisão de privacidade e validação de falsos aceites.

## Etapas propostas

1. Definir estados de interface e simular a experiência com texto e eventos fictícios, sem acesso ao microfone.
2. Mediante autorização específica, avaliar síntese de fala em português, incluindo cancelamento, sem transmitir dados privados.
3. Mediante autorização específica, avaliar a palavra de ativação e transcrição. O microfone deve iniciar desativado, exigir consentimento local e indicar visivelmente quando está disponível. Preferir processamento local, sem retenção de áudio.
4. Integrar a resposta conversacional somente ao caminho de comunicação ChatGPT aprovado e efetivamente disponível; não presumir que a fila GitHub ou o diagnóstico MCP oferece conversa em tempo real.
5. Avaliar eventual identificação do locutor em separado, sem usar voz como autenticação exclusiva de ações privilegiadas.

## Limites de autorização

A sessão de voz não altera autorização de arquivos, tela, mouse, teclado ou execução. Apenas ações já permitidas pela política local e pelo escopo vigente poderiam ser consideradas. Pedidos fora do escopo exigem uma autorização específica no painel. Não encaminhar áudio, transcrições privadas ou amostras de voz ao GitHub; não introduzir armazenamento de áudio, cadastramento biométrico, serviços externos ou execução de comandos neste incremento.

## Critérios de aceitação futuros

| Cenário | Resultado esperado |
| --- | --- |
| Microfone desativado | Nenhuma captura ou interação por voz. |
| Fala sem chamar "Luna" | Nenhuma resposta automática ou execução. |
| Palavra de ativação detectada | Indicação visível do estado e abertura de uma interação, sem aumentar permissões. |
| Fala de outra pessoa, TV ou reprodução gravada | Não conceder autorização privilegiada. |
| Transcrição ambígua | Pedir esclarecimento; não executar ação ambígua. |
| Comunicação indisponível | Informar a indisponibilidade, sem inventar resposta do ChatGPT. |
| Resposta falada | Português brasileiro; o texto exibido corresponde à resposta e o usuário pode interrompê-la. |
| Cancelamento, fechamento ou parada de emergência | Encerrar interação e liberar microfone quando houver implementação aprovada. |
| Ação fora da autorização vigente | Bloquear ou exigir consentimento local conforme a política existente. |

A validação deve distinguir testes automatizados de estados simulados, testes reais de áudio no Windows autorizados pelo usuário e testes de comunicação ponta a ponta. Uma aprovação do CI, por si só, não demonstra reconhecimento de voz, qualidade de áudio nem instalação no PC.

## Primeiro incremento: interpretação textual isolada

`integracoes/luna_voice_text.py` e `tests/test_voice_text.py` verificam a chamada inicial "Luna", uma solicitação na mesma frase, a continuação durante o estado ouvindo e o cancelamento explícito da conversa. Menções no meio da frase, palavras parecidas, transcrições sinalizadas como incertas e entradas novas durante processamento/resposta não disparam uma solicitação. Quando a voz está desativada, tudo é ignorado.

O componente só retorna uma classificação e, quando aplicável, texto para uma conversa futura. Não controla microfone, não reconhece locutor, não armazena dados, não executa ações e não está conectado à interface ou à sessão real. Um adaptador futuro deverá fornecer os estados reais, gerenciar silêncio/tempo de sessão, consentimento, cancelamento e autorização independentemente da interpretação textual. A classificação de pedido não é permissão para acessar arquivos, aplicativos ou o computador.

## Segundo incremento: estados de conversa simulados

`integracoes/luna_voice_session.py` representa somente estados e eventos, sem controlar áudio, tempo, conexão ou tarefas. Os testes combinam o interpretador textual com os eventos simulados:

- A sessão inicia desativada. Um evento explícito de habilitação, que um futuro adaptador só poderá emitir após consentimento local, permite aguardar a chamada.
- A chamada pode iniciar a escuta ou levar uma solicitação textual à fase de processamento. A fase de resposta exige evento de início efetivo da saída, não apenas a chegada de texto.
- Silêncio na escuta ou cancelamento volta à espera; falha e desativação retornam ao estado desativado. Transcrição incerta não renova a sessão.
- Cada mudança de fase incrementa uma geração. O adaptador deve associar eventos assíncronos à geração da fase que os originou, descartando resultados atrasados após cancelamento, falha ou desativação. Desativar independe da geração e invalida eventos anteriores mesmo quando a sessão já está desativada; uma habilitação enfileirada antes da revogação não reabre a sessão.

A máquina não mantém transcrições, não é fonte de consentimento e não concede permissões. O silêncio é um evento de teste, não detecção de áudio nem temporizador implementado. Um futuro adaptador deverá cancelar efetivamente captura e reprodução, validar consentimento e revogação, vincular as gerações às operações reais e representar estados confirmados na interface. Nenhuma integração ou acesso local é introduzido neste incremento.

## Terceiro incremento: preparação do texto para síntese

O módulo isolado `integracoes/luna_voice_output.py` prepara fragmentos de texto com idioma fixo `pt-BR`: até 4.096 caracteres de entrada e 240 por fragmento. A divisão prefere finais de frase e, quando necessário, espaços entre palavras; conserva o conteúdo e normaliza apenas espaços. Entradas vazias, excessivas, com palavras longas demais, caracteres de controle não suportados ou sinais de marcação `<` e `>` são recusadas sem truncar a resposta. Nesses casos, o futuro adaptador deverá manter a resposta visual, sem inventar fala.

Os testes usam texto fictício, inclusive acentos e pontuação. Não há síntese, reprodução, acesso ao microfone, armazenamento, envio de texto ou biblioteca de áudio. Os fragmentos não aparecem na representação padrão do plano, mas isso não substitui a obrigação do adaptador de nunca registrá-los em logs. A futura integração deve usar um motor local em modo de texto simples (sem SSML ou execução de comandos), verificar disponibilidade real de voz em português e só reproduzir após autorização específica. Antes de cada fragmento, deve validar a sessão vigente e permitir interrupção do áudio, descartando fragmentos antigos após cancelamento ou revogação. Nenhuma dessas operações reais é implementada por este módulo.

## Quarto incremento: progresso simulado da resposta falada

`integracoes/luna_voice_progress.py` mantém apenas três números: geração da sessão, total de fragmentos e quantidade concluída. O contador só é criado para uma fase de resposta já iniciada e deve receber confirmações individuais, na ordem e com a geração de origem. Duplicatas, saltos, confirmações atrasadas ou inválidas não aumentam o progresso. Depois de cancelar, desativar, falhar ou sair da fase de resposta, o contador anterior não representa a conversa atual.

Os testes usam os módulos de interpretação, sessão e preparação de texto em conjunto com eventos sintéticos de reprodução. O contador não guarda texto, não inicia ou encerra áudio, não concede autorização nem altera a sessão. Mesmo com todos os fragmentos confirmados, o término real exige um evento independente do futuro adaptador. Esse adaptador deverá manter uma única sessão contínua e um contador por geração, cancelar a reprodução de fato e nunca reaproveitar confirmações após recriar a sessão. A interface futura só deve mostrar progresso de eventos reais; não há integração visual ou de áudio neste incremento.
