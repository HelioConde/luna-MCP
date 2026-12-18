# Interação por voz — proposta para a LUNA

Estado: especificação de produto com primeiro componente isolado de interpretação textual, ainda sem integração de áudio nem validação no Windows. Este documento não concede acesso ao microfone, ao computador, a serviços externos ou a dados biométricos. A implementação de cada capacidade de execução ou captura exige autorização humana específica.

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
