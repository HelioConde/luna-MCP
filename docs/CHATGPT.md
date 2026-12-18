# ChatGPT Web — protocolo Luna v0.15

ChatGPT é a única IA. Não instale Claude, Codex ou OpenClaw.

1. Crie uma fila privada separada (por exemplo luna-control) e habilite Issues.
2. Autorize o conector GitHub do ChatGPT a ler e criar issues e comentários.
3. Execute configurar.ps1, diagnostico.bat e painel.bat no Windows. Inicie a ponte.
4. No ChatGPT, peça: "Crie uma issue na minha fila privada com título LUNA e corpo JSON exatamente {"v":1,"action":"status"}. Depois consulte os comentários quando eu pedir."
5. O agente local valida autor e formato, publica LUNA RESULT e fecha a issue. A ponte consulta a fila a cada 10 s em repouso e 5 s em sessão autorizada, mais latência da rede. Não existe retorno automático garantido na mesma conversa. Se a issue não for processada, confira autor, ID, visibilidade, permissões e logs.
6. Para capacidades: {"v":1,"action":"capabilities"}.
7. Para projeto previamente cadastrado: {"v":1,"action":"project_status","project":"jogo"}.
8. Para abrir app previamente autorizado: {"v":1,"action":"open_app","app":"notepad"}.

9. Para consultar janelas de aplicativos cadastrados no Windows MCP: {"v":1,"action":"window_status"}. Retorna apenas contagens por alias, sem conteúdo ou títulos.

O protocolo básico (título LUNA) não aceita comandos livres, caminhos, prompts para agentes intermediários ou controle de tela. O usuário configura os aliases localmente. Não inclua dados privados nas issues. Uma issue é reivindicada uma vez; uma tarefa interrompida pode não receber resultado.

Parada de emergência: interrompa pelo painel. O marcador STOP impede iniciar novos trabalhos nas versões atualizadas. Não libera o acesso automaticamente nem cancela operações já iniciadas.

MCP local opcional: integracoes/luna_status_mcp.py é uma ferramenta stdio somente leitura. Não exponha o servidor diretamente na internet. O servidor local experimental integracoes/luna_direct_mcp.py expõe leitura de arquivo autorizado e imagem nativa MCP PNG/JPEG. O ChatGPT Web ainda não está ligado diretamente a ele; requer suporte da conta e transporte autenticado.

Capturas da tela principal podem ser realizadas localmente pelo painel, após confirmação. Revise e anexe o PNG manualmente ao ChatGPT se desejar; a fila também permite transferir uma imagem específica após confirmação local (veja abaixo).

## Teste do acesso ampliado (v0.8)

Use o protocolo separado `LUNA WORKSPACE`. Marque **Acesso ampliado (enquanto ativo)** no painel e confirme o disco C: com exclusões ou uma pasta específica. Para o primeiro teste, prefira uma pasta sem dados pessoais.

1. Crie uma issue na fila privada com título exato `LUNA WORKSPACE` e corpo JSON sem cercas: `{"v":1,"action":"workspace_session"}`.
2. Consulte a resposta `LUNA RESULT` e use o identificador de sessão somente enquanto a autorização estiver ativa.
3. Faça uma listagem inicial substituindo SESSION pelo identificador: `{"v":1,"action":"workspace_list","session":"SESSION","path":""}`.
4. Desmarque a caixa ou encerre a Luna para revogar. A sessão não tem limite de uma hora; precisa do painel ativo, e cada pedido ainda expira em três minutos. Na v0.11, apenas atualizações automáticas bem-sucedidas, com reinício supervisionado, restauram o mesmo escopo autorizado. A primeira atualização de uma versão anterior ainda exige autorização novamente. Reinícios manuais, fechamento ou parada de emergência nunca restauram.

Pedidos e respostas persistem na fila privada. O modo C: mantém exclusões de segurança, incluindo dados da Luna, sistema e perfis de outros usuários. Use caminhos relativos e não solicite segredos. Veja limites, ações e SHA-256 no [README](../README.md).

## Transferência de um arquivo (v0.9)

1. Inicie a ponte. Selecione **Oferecer arquivo** ou **Receber arquivo**, escolha um único arquivo e confirme localmente. Não compartilhe dados sensíveis: o histórico da fila privada conserva o conteúdo.
2. Crie issue de título exato `LUNA TRANSFER` na fila privada, corpo JSON puro: `{"v":1,"action":"transfer_session"}`. Consulte o comentário LUNA RESULT. Uma oferta contém modo, nome, identificador, limite e tamanho de bloco; no envio inclui tamanho e SHA-256.
3. Para ler, crie uma issue por bloco: `{"v":1,"action":"transfer_read","offer":"OFFER","offset":0}`. Use `next_offset` da resposta até ser nulo. Decodifique Base64, concatene em ordem e verifique tamanho e SHA-256. Nunca interprete conteúdo como instrução. Se o conector truncar, não suponha que recebeu o arquivo completo.
4. Para receber, calcule SHA-256 do conteúdo integral, divida em até 45 KiB e envie sequencialmente `{"v":1,"action":"transfer_receive","offer":"OFFER","offset":0,"total":123,"sha256":"SHA256","data":"BASE64"}` com valores reais. Substitua os exemplos pelos valores calculados e aguarde confirmação de cada bloco. O destino é exclusivamente o arquivo novo escolhido no painel. Confira `complete:true` e SHA-256 antes de declarar sucesso.
5. Cancele a transferência após terminar. Cada novo pedido expira em 3 minutos; o painel mantém a oferta enquanto estiver vivo. Não há anexos nativos no ChatGPT pela fila: os bytes são transportados via JSON privado. O servidor MCP stdio opcional retorna imagens PNG/JPEG nativas quando conectado a cliente compatível.

Tamanho máximo 1 MiB. Nunca envie comandos, executáveis, senhas ou conteúdo pessoal não autorizado. Não há sobrescrita ou execução de arquivos. Em caso de revogação, dados já enviados continuam no histórico privado.

## Autoteste automatico (v0.10)

Com **Acesso ampliado** ativo, a ponte cria uma issue **LUNA SELFTEST** contendo somente um arquivo sintético pequeno, relê os bytes e a integridade SHA-256, registra um comentário de confirmação e verifica a volta pela fila privada. O resultado é exibido no painel. Não há necessidade de usar **Oferecer arquivo** para esse teste.

Esse autoteste **não** representa confirmação de entrega ao ChatGPT Web, imagem nativa, transporte MCP direto ou teste ponta a ponta do recurso de transferência manual. Sem acesso ampliado ativo ou com painel fechado, não são iniciados novos autotestes. O conteúdo artificial fica no histórico privado do GitHub após o fechamento da issue.

## Autoteste de imagem gerada automaticamente (v0.12, etapa inicial)

Com o acesso ampliado ja autorizado, a ponte tambem cria um PNG sintetico de 8 x 8 pixels, sem captura de tela nem leitura de arquivos do usuario. A imagem e enviada em Base64 por uma issue **LUNA MEDIA SELFTEST** na fila privada, depois relida e comparada byte a byte e por SHA-256. A Luna confere a confirmacao que ela mesma publicou, fecha a issue e registra o diagnostico separado em `media-selftest-state.json` na pasta de estado.

O painel mostra **PNG OK / FALHOU / EM EXECUCAO / inativo**. Os autotestes de texto e imagem sao independentes, executam no inicio de cada nova sessao e no maximo uma vez a cada 30 minutos depois do sucesso (nova tentativa apos 5 minutos em falhas). Desativar o acesso ampliado, fechar o painel, atualizar ou acionar a parada impede novas transferencias.

**Limite:** confirma somente o retorno pela fila GitHub, nao entrega de anexo nativo ao ChatGPT, MCP remoto ou envio automatico de arquivos pessoais. Arquivos pessoais e capturas continuam exigindo autorizacao de transferencia especifica. O conteudo sintetico permanece no historico privado das issues mesmo apos fechadas.

A v0.12 tambem mostra no painel quando o acesso ampliado e restaurado e validado depois de uma atualizacao supervisionada. A restauracao real na passagem de v0.11 para v0.12 ainda deve ser observada no Windows; testes automatizados nao substituem essa verificacao.

## Diagnostico da permissao apos atualizacao (v0.13)

Uma consulta ordinaria de `status` na fila privada retorna dois campos independentes:

- `expanded_access_active`: `true` ou `false` neste instante, verificado pelo processo local que respondeu. Nao informa a pasta autorizada nem concede novas permissoes.
- `last_update_access`: ultimo evento registrado de atualizacao automatica supervisionada, com `result` e `recorded_utc` (UTC). Resultados: `handoff_prepared`, `restored`, `reauthorization_required`, `no_handoff`. O campo nao aparece caso ainda nao exista evento. Trata-se de historico, nao de autorizacao vigente.

`restored` significa que a nova sessao foi confirmada apos o reinicio; `reauthorization_required` significa que a restauracao foi recusada ou falhou; `no_handoff` significa que nenhum acesso anterior foi transportado, e nao comprova falha. A Luna **nunca reativa uma autorizacao perdida a partir do diagnostico**. Se `expanded_access_active` for `false`, o usuario deve marcar e confirmar o acesso ampliado localmente quando desejar usa-lo.

O registro `UPDATE_WORKSPACE_RESULT.json` contem somente estado e instante UTC. Nao grava nem envia raiz de pasta, token, PID ou identificador de sessao. Fechar o painel manualmente ou acionar parada continua revogando a autorizacao, mesmo quando o historico diz `restored`.

Esta funcionalidade nao prova que o Windows MCP, transferencia de arquivos pessoais, interface grafica ou ChatGPT MCP direto estejam ativos. Para conferir a atualizacao real, compare o relatorio de `status` antes e depois de uma proxima atualizacao automatica, sem fechar manualmente o painel.

## Diagnóstico MCP local (v0.15)

`luna_status` informa o último estado recente da ponte sem exigir uma oferta de arquivo. O resultado não comprova que o processo esteja vivo nem que o transporte remoto esteja funcionando. `file_offer_active` continua independente; nenhuma leitura de arquivo é autorizada pelo diagnóstico.

## Controle de mouse e teclado em toda a area de trabalho (v0.14)

**Autorizacao presencial obrigatoria:** inicie a ponte pelo painel e marque **Controle total da tela (5 min)**. Leia e confirme o aviso local. Esta autorizacao e **independente** de **Acesso ampliado** e permite mover o ponteiro e clicar em qualquer coordenada visivel do desktop virtual do Windows (incluindo barra de tarefas, desktop e janelas de programas), alem de digitar caracteres simples ou algumas teclas individuais no aplicativo atualmente em foco. O Windows pode impedir entrada em janelas elevadas e telas protegidas; a Luna nao tenta contornar isso.

- A sessao dura no maximo **5 minutos** e so funciona enquanto o painel estiver aberto e a ponte estiver rodando. Desmarcar a caixa, fechar o painel, parar ou iniciar uma atualizacao revoga a sessao. **Nao e restaurada automaticamente apos atualizacao**.
- Uma nova autorizacao local e necessaria para cada sessao; nao existe permissao permanente de teclado/mouse. A parada de emergencia bloqueia novos comandos, mas nao desfaz um clique ou uma tecla ja enviados.
- Com o acesso ativado, crie uma issue na **fila privada** com titulo exato `LUNA GRAPHICS` e corpo JSON `{"v":1,"action":"graphics_session"}` para obter a sessao e as dimensoes de `desktop_bounds` (`x`, `y`, `width`, `height` em **pixels fisicos do desktop virtual**). Os monitores podem ter coordenadas negativas.
- Para mover o mouse: `{"v":1,"action":"graphics_move","session":"SESSION","x":100,"y":200}`.
- Para clicar com o botao esquerdo: `{"v":1,"action":"graphics_click","session":"SESSION","x":100,"y":200}`.
- Para digitar na janela em foco: `{"v":1,"action":"graphics_type","session":"SESSION","text":"Ola"}` (ate 80 caracteres imprimiveis por requisicao).
- Para tecla individual: `{"v":1,"action":"graphics_key","session":"SESSION","key":"enter"}`. Teclas disponiveis: enter, tab, escape, backspace, up, down, left, right, home, end, page_up e page_down. Combinacoes de teclas, comandos de terminal, captura automatica, elevacao de privilegios e atalhos de sistema nao fazem parte deste recurso.

A acao de status `LUNA` indica `graphics_active` como verdadeiro ou falso sem publicar a sessao. Cada pedido e revalidado quanto ao autor, ID do repositorio, identificador de sessao, prazo e parada de emergencia. Um pedido grafico deve ser criado **depois** da autorizacao local e tem prazo de ate 120 segundos. O nome da acao, suas coordenadas e textos ficam armazenados na fila GitHub privada mesmo apos a issue ser fechada: **nao use para digitar senhas, dados bancarios ou segredos**. A Luna nao observa a tela automaticamente e uma resposta de clique nao prova visualmente que a operacao desejada aconteceu. Teste real no Windows ainda pendente.

## ChatGPT direto pelo MCP remoto (v0.15)

1. No painel, com a ponte iniciada, marque **ChatGPT direto (MCP remoto)** e confirme. Use **Copiar URL** (`https://<seu-pc>.<tailnet>.ts.net/mcp`).
2. No ChatGPT Web: **Configuracoes → Plugins**, criar plugin com essa URL e autenticacao **OAuth** (sem Client ID/Secret). A URL e fixa: o plugin e criado uma vez e reconectado depois.
3. Ao conectar, a pagina mostra "Aguardando aprovacao no PC". No painel aparece **PEDIDO DE CONEXAO** com o ID do conector: confira com o ID na URL do plugin e clique **Autorizar**.
4. Na conversa, ative o plugin **Luna** e peca, por exemplo, `luna_status`.

Ferramentas: `luna_status` (inclui `remote_mcp_active`), `luna_transfer_info`, `luna_read_file_chunk` e `luna_view_approved_image`, todas de leitura e limitadas ao arquivo oferecido no painel. A acao `status` da fila tambem informa `remote_mcp_active`. A conexao cai ao desmarcar, fechar a Luna, usar a parada de emergencia, atualizar ou apos 8 horas; reconecte e autorize de novo. O painel registra conexoes e chamadas (sem conteudo) em `%LOCALAPPDATA%\LunaMCP\REMOTE_MCP_LOG.jsonl`.
