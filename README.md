# LUNA MCP — v0.15

Executor pessoal para Windows, inspirado no JARVIS. O ChatGPT Web é a única interface de IA desta fase. Claude, Codex, OpenClaw e outras IAs não são necessários nem aceitos no protocolo ativo.

## Arquitetura

ChatGPT Web → repositório privado de controle no GitHub → Luna no Windows → ferramentas locais autorizadas.

A comunicação usa o conector GitHub e Issues. Não é uma integração MCP remota direta do ChatGPT. A ponte consulta a fila a cada 10 segundos em repouso e 5 segundos durante uma sessão autorizada, além do tempo das chamadas de rede; falhas aumentam o intervalo. Isso não é streaming nem resposta automática garantida no chat. Um servidor MCP stdio local está disponível; a conexão direta a partir do ChatGPT Web ainda depende do suporte da conta e de um transporte autenticado.

## Instalação Windows

Instale [Git](https://git-scm.com/download/win), [Python 3.11+](https://www.python.org/downloads/windows/) com launcher py e Tkinter, e [GitHub CLI](https://cli.github.com/). Execute como usuário normal.

```powershell
git clone https://github.com/HelioConde/luna-MCP.git
cd luna-MCP
gh auth login --hostname github.com
```

Se já clonou o projeto, use `git pull --ff-only` na pasta existente após encerrar a ponte antiga.

Crie um repositório separado **privado**, com Issues habilitadas, para receber solicitações. Exemplo, substituindo SEU_USUARIO:

```powershell
gh repo create SEU_USUARIO/luna-control --private
.\configurar.ps1
.\diagnostico.bat
.\painel.bat
```

Autorize o conector GitHub do ChatGPT para a fila privada. O repositório de código nunca deve receber comandos, respostas ou credenciais. Se o PowerShell bloquear o configurador, revise o script e configure manualmente copiando config.example.json para %LOCALAPPDATA%\LunaMCP\config.json. Preencha repository, allowed_author e, preferencialmente, allowed_author_id (ID numérico GitHub).

Se já configurou uma versão anterior, preserve os campos válidos; o campo openclaw antigo é ignorado. Não execute simultaneamente versões antigas.

## Painel local

- Iniciar ponte: inicia o executor restrito, sem prompts presenciais.
- ONLINE (GitHub) significa consulta recente à fila privada concluída pelo processo deste painel; não comprova a conexão MCP direta nem que uma solicitação do ChatGPT foi executada. Se a fila estiver desatualizada ou falhar, consulte **Log local**. Se a ponte encerrar, o painel exibe o código de saída do processo (0 indica encerramento normal, não comprova conectividade).
- Configuração: abre o JSON local. Alterações exigem reiniciar a ponte.
- Histórico local: mostra horário UTC, issue, ação e etapa (claimed, handled, reported). Reported significa resposta publicada e issue fechada, não que a operação solicitada tenha sido bem-sucedida. O histórico não registra conteúdo dos pedidos ou respostas.
- Parada de emergência: cria marcador STOP persistente e encerra o processo iniciado pelo painel. Outras instâncias atualizadas conferem esse marcador antes de executar novas operações. Não desfaz operações já iniciadas, não fecha aplicativos externos e não garante cancelamento de uma solicitação de rede em andamento.
- Para liberar a parada, use Iniciar ponte e confirme. Se houver outra instância, encerre-a antes.

Os dados ficam em %LOCALAPPDATA%\LunaMCP. A ponte usa um bloqueio de processo e o SQLite impede reivindicar a mesma issue duas vezes. Se uma tarefa for interrompida depois da reivindicação, analise antes de enviar nova issue. Não há serviço oculto nem inicialização automática com Windows. O painel pode reiniciar a própria Luna após uma atualização autorizada.

## Atualizações automáticas (v0.5)

Faça o último pull manual para instalar este atualizador. Encerre a versão anterior, execute `git pull --ff-only` na pasta da Luna e abra `painel.bat`. No painel, marque **Atualização automática** e confirme uma vez. A autorização fica em %LOCALAPPDATA%\LunaMCP\AUTO_UPDATE; desmarque para revogar. **Verificar agora** consulta a versão mesmo com a atualização automática desligada, sem instalar.

A Luna verifica o GitHub ao abrir o painel e aproximadamente a cada 10 minutos enquanto ele estiver aberto. A ponte deve ser iniciada pelo painel para permitir pausa e retomada automáticas. O atualizador não funciona como serviço do Windows e não atualiza outros projetos.

Fluxo:

1. Verifica a raiz do repositório, origin oficial HTTPS, branch main, ausência de operações Git em andamento e árvore de trabalho limpa (inclusive arquivos não rastreados não ignorados).
2. Consulta o SHA remoto e exige execução bem-sucedida do workflow tests.yml para aquele commit exato na main.
3. Com a autorização local ativa, solicita que a ponte termine a tarefa já reivindicada antes de sair. Aguarda também capturas locais em andamento.
4. Obtém o bloqueio de execução e captura, busca o commit exato e atualiza com fetch + merge --ff-only, equivalente a pull fast-forward. Não usa reset, stash, força, rebase ou troca de branch.
5. Reinicia o painel através do launcher e retoma a ponte somente se estava ativa e a parada de emergência não estiver marcada.

Se houver alterações locais, commits divergentes, falhas de rede, testes não aprovados, outra instância ativa ou parada de emergência, a atualização não prossegue. Não são baixadas automaticamente novas versões do Windows MCP nem instaladas dependências adicionais. Atualizações podem exigir intervenção manual quando houver mudanças de dependências. O histórico fica em %LOCALAPPDATA%\LunaMCP\update.log. Configuração, histórico SQLite e ambiente virtual são preservados.

Apenas habilite o atualizador se confiar nos responsáveis pelo repositório: testes aprovados não equivalem a auditoria de segurança ou assinatura criptográfica do código. O mecanismo confia na branch main do repositório oficial. Não aceite alterações desconhecidas nessa branch. O marcador STOP impede iniciar ou continuar novas atualizações antes do merge; não interrompe um merge já iniciado.

## Melhorias automáticas (v0.6)

No painel, habilite **Atualização automática** e depois **Melhorias automáticas**. A confirmação local autoriza a tarefa programada do ChatGPT a analisar, preparar, testar e publicar pequenas melhorias no próprio repositório Luna, sem nova confirmação para cada mudança. A tarefa do ChatGPT deve estar configurada separadamente para consultar a fila privada HelioConde/luna-control a cada hora. Sem essa tarefa, os pedidos ficam na fila.

Enquanto a ponte está ativa, a Luna cria no máximo um pedido por dia (título LUNA REVIEW), com versão, porcentagem livre do disco, contagens agregadas de apps/projetos, indicador Windows MCP e atualização automática. Nenhum caminho, arquivo, nome de projeto, log bruto, credencial, captura ou conteúdo pessoal é incluído. A autorização remota é um prazo de cinco minutos renovado a cada dois minutos em um pedido aberto; sem renovação, não deve haver novas alterações. Desmarcar o modo ou a atualização automática tenta fechar o pedido na próxima consulta; se a ponte for encerrada ou estiver sem rede, a autorização expira. Operações já iniciadas e mudanças já publicadas não são revertidas.

O ChatGPT pode preparar uma pequena alteração em branch separada, publicar PR, acrescentar testes e verificar o CI antes de mesclar, somente para melhorias de interface sem mudança de permissões, diagnósticos agregados e documentação/testes. A autorização deve ser conferida antes de cada escrita e do merge. Não permite alterar o próprio mecanismo de consentimento, comunicação, atualização, permissões, ferramentas de execução ou CI; nem acessar outro projeto ou modificar diretamente o PC. O atualizador v0.5 instala commits de main que passaram nos testes. Alterações de segurança ou ampliação de acesso exigem revisão e autorização separadas. O botão não concede acesso total equivalente ao de um agente local.

## Acesso ampliado ao disco C: ou a uma pasta (v0.8)

Este modo é independente das melhorias automáticas. Não equivale ao acesso total de um agente local e não concede terminal remoto irrestrito pela fila GitHub. A Luna exige o ID numérico do autor configurado e a fila privada oficial do proprietário.

1. Inicie a ponte. Marque **Acesso ampliado (enquanto ativo)**. Escolha Sim para autorizar o disco local C: com exclusões de segurança, ou Não para escolher uma pasta específica; confirme a autorização.
2. Não há duração fixa da sessão: ela permanece ativa enquanto a caixa está marcada, o painel está aberto e a ponte está ativa. Desmarcar, fechar, parar ou reiniciar manualmente a Luna revoga a autorização. Na **v0.11**, somente uma atualização automática concluída com sucesso e supervisionada pelo launcher pode restaurar a mesma pasta autorizada após o reinício do painel. A primeira atualização a partir da versão anterior ainda exige reativação presencial; após isso, atualizações futuras podem preservar a seleção aprovada na v0.11. Não restaura após falhas, expiração, parada de emergência ou reinício normal. O processo do painel precisa permanecer vivo e renovar a presença local; se travar, a autorização falha em até 45 segundos. A alteração já feita não é desfeita. Pedidos individuais continuam limitados a três minutos.
3. Pelo ChatGPT Web, crie uma issue privada com título exato LUNA WORKSPACE e corpo JSON sem cercas:

```json
{"v":1,"action":"workspace_session"}
```

A resposta devolve o identificador de sessão (vinculação temporal, não uma credencial de autenticação). Substitua SESSION pelo identificador. Todos os pedidos expiram após três minutos e são consumidos uma única vez.

| Ação | Exemplo de corpo |
|---|---|
| Listar pasta | `{"v":1,"action":"workspace_list","session":"SESSION","path":""}` |
| Ler texto | `{"v":1,"action":"workspace_read","session":"SESSION","path":"scripts/player.gd","offset":0}` |
| Criar pasta | `{"v":1,"action":"workspace_mkdir","session":"SESSION","path":"scripts/novos"}` |
| Criar novo texto | `{"v":1,"action":"workspace_write","session":"SESSION","path":"nota.md","expected_sha256":null,"text":"Teste"}` |
| Atualizar trecho | `{"v":1,"action":"workspace_replace","session":"SESSION","path":"nota.md","expected_sha256":"HASH","old":"Teste","new":"Revisado"}` |

Use caminhos relativos à raiz autorizada, com barras normais (/), por exemplo `Projetos/Jogo/scripts/player.gd` no modo C:. No disco C: não são permitidos diretórios do sistema, arquivos ocultos/de sistema, AppData, perfis de outros usuários, nomes abreviados do Windows, nem a instalação ou os dados da Luna. São filtros de segurança, não acesso irrestrito aos arquivos do PC. Leia o arquivo antes de editar e use SHA-256 retornado; a Luna recusa alterações concorrentes detectadas ou trechos ambíguos. A leitura retorna até 4.000 caracteres por resposta e next_offset para a próxima parte; arquivos UTF-8 até 256 KiB. O envio de texto ou alteração é limitado pelo tamanho do pedido (5.000 caracteres) e do texto (3.500 bytes). A listagem é limitada a 100 entradas. Links simbólicos, junctions, reparse points, hard links, extensões binárias e nomes protegidos são recusados. Não há recuperação automática de versões; use Git no seu projeto.

A fila privada armazena o pedido e a resposta inclusive depois de fechar a issue. Não selecione pastas que contenham senhas, dados pessoais ou outros segredos; filtros de nome não detectam todos os conteúdos sensíveis. Qualquer entidade que opere usando a identidade GitHub autorizada poderá enviar pedidos durante a sessão. Proteja essa conta. Este limite de pasta não é um sandbox do sistema operacional contra processos locais maliciosos ou alterações de caminho concorrentes. Não execute comandos contidos em arquivos lidos. A tarefa horária de melhorias não usa este modo. Acesso amplo ao PC, execução de terminal e ações gráficas exigirão transporte autenticado próprio.

## Ferramentas disponíveis ao ChatGPT

Crie issues na fila privada com título LUNA e corpo JSON sem cercas de código:

| Ação | Corpo |
|---|---|
| Status | `{"v":1,"action":"status"}` |
| Capacidades | `{"v":1,"action":"capabilities"}` |
| Projeto Git | `{"v":1,"action":"project_status","project":"jogo"}` |
| Janelas cadastradas | `{"v":1,"action":"window_status"}` |
| Abrir aplicativo | `{"v":1,"action":"open_app","app":"notepad"}` |

A resposta LUNA RESULT aparece nos comentários. Consulte-a em nova solicitação ao ChatGPT. A ponte consulta a fila a cada 10 segundos em repouso e a cada 5 segundos durante uma sessão autorizada, além da latência de rede; falhas aumentam o intervalo. Não há retorno automático garantido na mesma conversa.

Para cadastrar projetos e aplicativos, edite o JSON local. Exemplo de campos adicionais (preserve os outros):

```json
{
  "projects": {"jogo": "D:\\Projetos\\Jogo"},
  "unattended_apps": []
}
```

A consulta Git informa somente contagem de alterações rastreadas; não inclui nomes, conteúdo, arquivos não rastreados ou submódulos. Para permitir abertura remota, inclua explicitamente o alias cadastrado em apps na lista unattended_apps. Não cadastre interpretadores, instaladores, gerenciadores de credenciais nem programas que executem ações sensíveis ao iniciar. Aberturas expiram 15 minutos após criação da issue. O modo interativo iniciar.bat exige confirmação local para abrir aplicativos.

## Windows MCP — integração direta (opcional)

A Luna agora usa o servidor standalone [Windows MCP](https://github.com/sbroenne/mcp-windows) por stdio, sem outra IA. A integração está desativada por padrão.

1. Baixe o ZIP correspondente à arquitetura do PC em [Releases](https://github.com/sbroenne/mcp-windows/releases).
2. Compare o SHA256 do ZIP com o arquivo SHA256SUMS.txt publicado na mesma release; extraia para uma pasta local confiável.
3. Encerre a ponte antiga e execute:

```powershell
.\preparar-mcp.bat
.\configurar-windows-mcp.ps1 -ServerExe "C:\Tools\windows-mcp\Sbroenne.WindowsMcp.exe"
.\painel.bat
```

O configurador exige confirmação e registra o SHA256 do executável extraído. A Luna recusa um binário alterado até nova autorização local. A verificação do ZIP contra a release é responsabilidade do usuário. Instalação de dependências requer internet. O ambiente virtual é usado pelos inicializadores quando presente.

Para consultar janelas, adicione os aliases autorizados em windows_mcp.observed_apps no JSON local. Exemplo: `{"editor":"notepad","jogo":"godot"}`. Use os nomes reais dos processos, sem caminhos. Reinicie a ponte.

Na fila privada, use título LUNA e corpo `{"v":1,"action":"window_status"}`. O resultado contém apenas o número de janelas visíveis por alias cadastrado, sem títulos, identificadores ou conteúdo. Se a versão instalada devolver formato incompatível, a consulta retorna erro, nunca a resposta bruta. O desktop deve estar desbloqueado.

No painel, **Capturar PNG** solicita consentimento para captura da tela principal e permite escolher um novo arquivo local. Revise a imagem antes de compartilhá-la manualmente no ChatGPT. Para compartilhar uma imagem específica pela fila, use **Oferecer arquivo** após revisar a captura. Não há ferramenta remota de captura automática.

O adaptador usa as ferramentas documentadas window_management e screenshot_control do projeto externo. Não há controle de teclado/mouse nem execução arbitrária de ferramentas MCP. Os testes simulam respostas do servidor; a compatibilidade binária e captura real precisam de validação em Windows.

## Comunicação e arquivos (v0.9)

- **Oferecer arquivo**: selecione e confirme UM arquivo para o ChatGPT consultar pela fila privada.
- **Receber arquivo**: selecione e confirme UM novo caminho de destino, sem sobrescrever outro arquivo.
- Limite de 1 MiB; PNG, JPEG, WebP, GIF, PDF e texto UTF-8 (TXT, MD, CSV e JSON). A transmissão usa blocos Base64 de até 45 KiB de dados brutos e SHA-256. Não há execução, descompactação ou abertura automática do conteúdo. A validação de assinatura de formato não é antivírus.
- A oferta é revogável pelo painel, parada, encerramento ou manutenção. Uma nova oferta substitui a anterior. Não depende de acesso ampliado ao disco. Conteúdos transmitidos permanecem no histórico privado do GitHub; não compartilhe segredos. Cancelar não apaga dados já transmitidos nem arquivos concluídos.
- Consulte [o protocolo de transferência](docs/CHATGPT.md). O conector pode limitar o tamanho do resultado; arquivos devem ser reconstruídos localmente ou por uma ferramenta que suporte os blocos. Não há anexos nativos no chat pela fila GitHub.

### Autoteste de comunicação (v0.10)

Com a ponte aberta e **Acesso ampliado (enquanto ativo)** autorizado, a Luna inicia o autoteste sem cliques extras e repete a cada 30 minutos (ou em 5 minutos se o teste falhar). Depois de desmarcar a caixa ou fechar o painel, nenhum novo teste é iniciado. Uma nova sessão autorizada dispara um teste novo.

A Luna cria um pequeno arquivo `probe.txt` de conteúdo **100% sintético** numa pasta temporária, calcula SHA-256 e envia apenas esse conteúdo gerado para uma issue `LUNA SELFTEST` na **fila privada**. Ela relê a issue, valida cada byte e o hash, publica uma confirmação sintética, relê o comentário e encerra a issue. O arquivo temporário é apagado. Nunca seleciona, lê ou transmite documentos pessoais, imagens, outras pastas ou arquivos do usuário.

O painel distingue os estados **Autoteste OK**, **falhou**, **em execução** ou **inativo**. O resultado local fica em `selftest-state.json` na pasta privada de estado da Luna. Issues fechadas e comentários podem permanecer no histórico do GitHub, contendo somente bytes sintéticos. **A confirmação é apenas da ida e volta pela fila GitHub**: não confirma recebimento nesta conversa do ChatGPT, a operação do antigo protocolo de transferência por blocos nem um MCP direto. Os testes de ponta a ponta no PC continuam pendentes.

### MCP direto (local, experimental)

Se desejar testar com um cliente MCP stdio autorizado, execute na raiz, depois de preparar o ambiente opcional:

```powershell
.\preparar-mcp.bat
.\.venv\Scripts\python.exe integracoes\luna_direct_mcp.py
```

O servidor expõe consultas de status, metadados, leitura em blocos e imagem PNG/JPEG nativa MCP, somente de arquivo oferecido localmente. Não abre porta, não concede acesso ao disco e não recebe arquivos via MCP nesta versão. Para ChatGPT Web é necessário um transporte remoto autenticado oficialmente suportado (por exemplo, túnel seguro MCP quando disponível), uma conta compatível e configuração explícita. Não publique servidor local na internet. O ChatGPT Plus não tem garantia de acesso a aplicativos MCP personalizados completos; a fila privada permanece o caminho operacional.

## Segurança

Fila privada obrigatória, identificação de autor, formato JSON estrito, lista de ações e aliases autorizados, sem shell remoto livre. A fila é dedicada, somente os 100 pedidos abertos mais recentes são consultados. Não adicione colaboradores não confiáveis e não publique credenciais ou dados pessoais. Não exponha portas do PC diretamente à internet. O conector deve criar issues com a identidade autorizada; valide isso no primeiro teste real.

## Projetos de referência

- [Windows MCP](https://github.com/sbroenne/mcp-windows): dependência opcional para observação de janelas e captura local. O controle grafico de mouse/teclado v0.14 usa Win32 local e nao exige instalar esse servidor.
- [OpenClaw](https://github.com/openclaw/openclaw): referência histórica, não instalar nesta fase. O antigo script experimental integracoes/registrar-windows-mcp.ps1 não integra o fluxo atual. O adaptador de IA foi retirado da ponte ativa na v0.3 e permanece apenas no histórico Git.

Nenhum código desses projetos foi copiado; o Windows MCP é uma instalação externa opcional, utilizada através do SDK MCP.

## Roadmap

- [x] Ponte restrita e consultas básicas.
- [x] Painel local, histórico e parada persistente.
- [x] Comunicação de status real ChatGPT Web ↔ Windows validada (issue privada #1).
- [x] Adaptador direto Windows MCP e captura local (testes simulados).
- [ ] Validar Windows MCP real e a transferência no PC.
- [x] Protocolo de transferência localmente autorizado de imagens e arquivos pela fila (v0.9; validação real pendente).
- [x] Autoteste sintético autônomo da ida e volta na fila GitHub (v0.10; validação no Windows real pendente).
- [x] Diagnóstico de transferência automática de PNG sintético pela fila privada (v0.12; Windows real pendente; não é entrega nativa ao ChatGPT).
- [ ] Confirmar recebimento nativo pelo ChatGPT sem passar por consulta manual à fila.
- [x] Consulta adaptativa da fila (5 segundos em sessão ativa; não é comunicação em tempo real).
- [x] Servidor stdio MCP experimental de leitura e imagens.
- [x] Controle grafico temporario (5 minutos) com autorizacao local independente para clicar em qualquer ponto da tela e digitar na janela em foco (v0.14; teste real no Windows pendente).
- [x] Consultas e edição de textos em pasta ou disco C: com exclusões, enquanto a caixa e o painel estiverem ativos (v0.8; teste real pendente).
- [x] Transporte MCP remoto autenticado: ChatGPT Web direto via Tailscale Funnel + OAuth com aprovacao no painel, somente leitura (v0.15; validado no Windows real em 16/12/2026: registro, aprovacao no painel e `luna_status` pelo ChatGPT Web).
- [x] Atualizador automático opt-in da própria Luna, com testes e fast-forward.
- [ ] Validar atualização e reinício completos em Windows real (incluindo retomada de acesso ampliado v0.11 → v0.12).
- [x] Handoff de acesso ampliado apenas em atualizações automáticas bem-sucedidas (v0.11; Windows real pendente).
- [x] Consulta read-only do estado atual do acesso ampliado e do resultado da ultima atualizacao automatica (v0.13; testes de Windows real pendentes).
- [x] Pedido automático de melhorias com consentimento renovável (v0.6); validação integrada pendente.
- [ ] Canal autenticado para acesso amplo ao PC, com confirmação e revogação independentes.
- [ ] Inicialização automática opcional, visível e revogável.

## Atualizacao v0.12 — primeira etapa

A ponte gera somente um PNG sintetico 8x8, envia pela fila privada e confirma byte a byte e SHA-256 na leitura de retorno. O resultado aparece em uma linha propria do painel, separado do autoteste de arquivo TXT. Isso **nao** transfere arquivos pessoais automaticamente, nao envia capturas de tela e nao comprova recebimento nativo pelo ChatGPT Web. Para arquivos do usuario, continua obrigatoria a selecao e a autorizacao individual. Com o acesso ampliado ativo, os autotestes sao automaticos e interrompidos quando a sessao e revogada.

Quando uma atualizacao supervisionada restaura a autorizacao, o painel verifica uma sessao nova com o mesmo escopo e informa se foi restaurada ou se precisa de nova autorizacao. A validacao real de Windows apos a transicao v0.11 → v0.12 continua pendente.

## Atualizacao v0.13 — diagnostico remoto e seguranca

A consulta `status` na fila privada agora informa `expanded_access_active` em tempo de consulta e `last_update_access` com o resultado da ultima restauracao de acesso apos atualizacao (`handoff_prepared`, `restored`, `reauthorization_required` ou `no_handoff`). O resultado historico **nao** concede acesso nem substitui o sinal atual. Sao persistidos apenas o resultado e o instante UTC, nunca caminhos de arquivos, tokens ou sessoes. Caso a restauracao falhe, a Luna revoga a sessao e indica que nova confirmacao local e necessaria.

A transicao real de v0.12 para v0.13 e a confirmacao apos reiniciar o Windows permanecem pendentes: os testes automatizados nao comprovam o comportamento no computador do usuario. Veja `docs/CHATGPT.md` para interpretar a consulta.

## Atualizacao v0.14 — mouse e teclado na tela inteira

O painel agora tem uma permissao separada **Controle total da tela (5 min)**. A confirmacao local permite ao ChatGPT enviar movimentos do mouse e cliques com o botao esquerdo para **qualquer posicao do desktop virtual do Windows**, inclusive areas de trabalho, barra de tarefas e janelas de qualquer programa. Permite tambem digitar texto simples e algumas teclas individuais no aplicativo em foco; nao oferece atalhos de sistema, shell, captura automatica nem controle de privilegios elevados. A permissao grafica **nao depende do acesso ampliado de arquivos**, e e revogada quando expira, ao desmarcar a opcao, fechar/parar a Luna ou atualizar. **Nao e restaurada na proxima atualizacao.**

O protocolo usa `LUNA GRAPHICS` na fila privada, com comandos limitados `graphics_session`, `graphics_move`, `graphics_click`, `graphics_type` e `graphics_key`. Coordenadas sao em pixels fisicos do desktop virtual e podem ser negativas em multiplos monitores. A consulta `status` informa apenas `graphics_active`. O texto digitado fica registrado no GitHub privado; nao insira senhas, credenciais ou informacoes sensiveis. A confirmacao do Windows de envio de entrada **nao** comprova que o clique produziu o efeito esperado na interface.

**Pendente:** validacao real no Windows, com usuario aprovando o escopo localmente e conferindo acao e revogacao. O CI valida apenas codigo e simulacoes. Veja `docs/CHATGPT.md` para o protocolo.

## Atualizacao v0.15 — ChatGPT direto (MCP remoto)

O painel tem a opcao **ChatGPT direto (MCP remoto)**. Ligada, a Luna publica um servidor MCP (Streamable HTTP) pelo **Tailscale Funnel** em `https://<seu-pc>.<tailnet>.ts.net/mcp`, e o ChatGPT Web fala direto com o PC, sem a fila de Issues. A fila continua sendo o caminho padrao.

- **Somente leitura:** `luna_status`, `luna_transfer_info`, `luna_read_file_chunk` e `luna_view_approved_image` (arquivo oferecido no painel). Mouse, teclado e acesso ampliado nao passam por este canal.
- **Login OAuth proprio:** cada conexao nova abre uma pagina "Aguardando aprovacao no PC"; o painel mostra o pedido com o **ID do conector** (o mesmo da URL do plugin no ChatGPT) e os botoes **Autorizar**/**Recusar**. Robos varrem enderecos publicos em minutos: nunca autorize um pedido que voce nao iniciou.
- **Limites:** sessao de no maximo 8 h; token de 1 h; um cliente conectado por vez; um pedido pendente por vez (3 min). So aceita retorno em `https://chatgpt.com/connector/oauth/<id>`.
- **Revogacao:** desmarcar, fechar a Luna, parada de emergencia, atualizacao, ponte encerrada ou painel travado (45 s) apagam tokens, encerram o servidor e desligam o Funnel. Nada e restaurado depois.

Requisitos: [Tailscale](https://tailscale.com/download/windows) instalado e logado, com HTTPS e Funnel habilitados na conta (o primeiro `tailscale funnel` mostra o link), e `.\preparar-mcp.bat` executado. No ChatGPT: **Configuracoes → Plugins**, criar plugin com a URL acima e autenticacao **OAuth**. Detalhes em `docs/CHATGPT.md`.

## Atualização v0.15 — diagnóstico e estabilidade

O painel distingue a consulta à fila GitHub do MCP direto e apresenta o código de saída da ponte. O diagnóstico local rejeita metadados inválidos ou desatualizados. O servidor MCP local pode consultar o último estado registrado da ponte mesmo sem oferta de arquivo; esse estado não comprova que o processo ainda esteja vivo. A conexão MCP direta pelo ChatGPT Web, as transferências no computador real e o controle gráfico ainda precisam de validação prática. As permissões existentes e a parada de emergência não foram alteradas.

## Diagnóstico de comunicação sem rede

Para separar problemas de instalação local de falhas da fila GitHub, execute `py -3 luna_bridge.py --local-doctor` (ou `.venv\Scripts\python.exe luna_bridge.py --local-doctor` se usar o ambiente virtual). O relatório JSON informa a versão do Python e da Luna, presença do GitHub CLI e do pacote MCP, presença do arquivo de configuração, parada, manutenção e último estado registrado da ponte. Não lê o conteúdo da configuração nem realiza chamadas de rede. A presença do pacote MCP não comprova que o servidor funciona, e o heartbeat não comprova que a ponte continua viva. Use `diagnostico.bat` para apresentar primeiro o diagnóstico local e depois verificar a fila GitHub. O launcher mostra os códigos de saída das duas etapas e retorna um código diferente de zero se alguma delas falhar; o código local tem prioridade quando ambas falham. Um código zero do diagnóstico local indica que o relatório foi produzido, não que todos os componentes estão disponíveis.

## Autoteste do MCP local

Depois de executar `preparar-mcp.bat`, abra `diagnostico-mcp.bat` ou execute `.venv\Scripts\python.exe integracoes\luna_mcp_probe.py` na raiz do projeto. O launcher informa se o ambiente virtual está ausente e preserva o código de saída do autoteste. O teste usa um diretório temporário vazio, inicia o servidor stdio local, negocia o protocolo, confere a lista exata de ferramentas, consulta `luna_status` e exige que as três ferramentas de transferência recusem pedidos com o estado isolado, sem oferta de arquivo. Os identificadores usados são fictícios. Não acessa arquivos pessoais, não abre portas e não altera permissões. O resultado `local_mcp: passed` confirma apenas o protocolo local nesse ambiente; não confirma a conexão remota com o ChatGPT. A suíte padrão testa a validação das respostas e a sequência de chamadas com um cliente simulado, sem depender do SDK opcional; a execução do autoteste completo requer o SDK instalado.

## Testes

`py -3 -m unittest discover -s tests -v`

GitHub Actions compila os módulos e executa a suíte em Windows e Linux. A interface Tkinter e a comunicação com o PC real ainda requerem testes manuais. Consulte [o guia ChatGPT](docs/CHATGPT.md).
