# LUNA MCP — v0.2

Assistente pessoal Windows inspirado no JARVIS, com **ChatGPT Web como única interface de IA na fase atual**. A Luna é o executor local, sem exigir Claude, Codex, outro modelo local ou uma chave da API da OpenAI para a ponte GitHub. O código de integração opcional com OpenClaw fica reservado para avaliação futura, desabilitado por padrão.

## Componentes

| Componente | Estado |
|---|---|
| Ponte GitHub privada | Implementada; conexão real pendente |
| Status remoto básico | Implementado, incluindo espaço livre em disco |
| Consulta de projetos Git cadastrados | Implementada; somente contagem de alterações rastreadas |
| Modo remoto restrito | Implementado; consultas e aplicativos pré-autorizados |
| Abertura de aplicativo cadastrado | Implementada; confirmação local ou pré-autorização explícita |
| OpenClaw | Adaptador experimental preservado, fora do fluxo atual e desabilitado por padrão |
| Windows MCP (mouse, teclado, tela) | Integração direta com a Luna a desenvolver; script experimental anterior preservado |
| Servidor MCP de status | Código fornecido; teste de protocolo pendente |
| Claude e Codex | Fora do escopo desta fase |
| Voz e memória | Evoluções futuras |
| MCP direto no ChatGPT Web | Não implementado; depende de acesso a plugins personalizados |

## 1. Preparar Windows

Use Windows 10/11 em sessão de usuário normal. Instale [Git](https://git-scm.com/download/win), [Python 3.11+](https://www.python.org/downloads/windows/) com launcher py e [GitHub CLI](https://cli.github.com/). Não execute como administrador.

Em PowerShell:

```powershell
git clone https://github.com/HelioConde/luna-MCP.git
cd luna-MCP
gh auth login --hostname github.com
```

Crie um repositório privado separado para a fila (Issues habilitadas). Por exemplo, pela interface GitHub ou pelo comando abaixo, substituindo SEU_USUARIO:

```powershell
gh repo create SEU_USUARIO/luna-control --private
```

Autorize o plugin GitHub do ChatGPT a acessar a fila privada. Não use o repositório público de código para pedidos ou respostas.

```powershell
.\configurar.ps1
py -3 -m unittest discover -s tests -v
.\diagnostico.bat
.\iniciar-remoto.bat
```

Caso a política de execução bloqueie o script, leia e revise o arquivo; não desabilite a política globalmente. É possível configurar manualmente: copie config.example.json para %LOCALAPPDATA%\LunaMCP\config.json e preencha repository e allowed_author.

Para o primeiro teste, crie uma issue com título LUNA e corpo exatamente:

```json
{"v":1,"action":"status"}
```

Veja [guia ChatGPT](docs/CHATGPT.md). A resposta aparece nos comentários da issue. O agente local exige que o autor tenha o login configurado.

## Modo remoto restrito (v0.2)

`iniciar-remoto.bat` funciona sem prompts locais. Por padrão, somente consultas são permitidas; aplicações precisam ser pré-autorizadas no arquivo local de configuração. `iniciar.bat` conserva o modo interativo original.

No arquivo **%LOCALAPPDATA%\LunaMCP\config.json**, adicione opcionalmente os campos abaixo (exemplo de valores, não copie caminhos sem verificar):

```json
{
  "projects": {"jogo": "D:\\Projetos\\Jogo"},
  "unattended_apps": []
}
```

Preserve os outros campos existentes. Para permitir a abertura remota de um aplicativo, adicione seu alias previamente cadastrado em apps à lista unattended_apps. Deixe a lista vazia se desejar apenas consultas. Não cadastre interpretadores, instaladores, gerenciadores de credenciais ou programas que executem ações sensíveis ao iniciar.

Exemplos de corpo de issue com título LUNA:

- `{"v":1,"action":"capabilities"}` — lista aliases e permissões sem caminhos locais.
- `{"v":1,"action":"project_status","project":"jogo"}` — contagem de alterações Git rastreadas; não inclui nomes de arquivos, conteúdo, arquivos não rastreados ou submódulos.
- `{"v":1,"action":"open_app","app":"notepad"}` — abre aplicativo somente quando autorizado.

Pedidos de abertura ou envio ao OpenClaw com mais de 15 minutos são recusados. Use o modo interativo para OpenClaw; o modo remoto não aceita prompts livres para agentes. Não é necessário manter uma janela de confirmação aberta para consultas, mas o computador precisa estar ligado e a ponte em execução.

## 2. OpenClaw — referência futura, não instalar nesta fase

Instale e configure o [OpenClaw oficial](https://github.com/openclaw/openclaw) ou o [Windows Hub oficial](https://github.com/openclaw/openclaw-windows-node). Consulte [a documentação Windows](https://docs.openclaw.ai/platforms/windows). Mantenha o Gateway no loopback e configure o modelo e a autenticação seguindo as instruções oficiais. Custos e limites dependem do provedor utilizado.

Para ligar a ponte Luna ao CLI instalado localmente, localize o node.exe e o entrypoint JavaScript real da sua instalação OpenClaw. Configure os caminhos absolutos em %LOCALAPPDATA%\LunaMCP\config.json, campo openclaw, escolha o agente e habilite enabled. A instalação Windows Hub isolada pode não disponibilizar esse entrypoint ao processo local; nesse caso mantenha o adaptador desativado até configurar um CLI compatível. Verifique o comando `openclaw agent --help` e o Gateway antes de testar.

O adaptador usa a interface documentada `openclaw agent --agent main --message-file ... --json`, sem shell e com confirmação local. A resposta não é compartilhada automaticamente.

A seção anterior é mantida como documentação experimental para eventual reutilização. Na fase atual, mantenha openclaw.enabled em false e pule esta instalação. Não configure Claude, Codex nem provedores adicionais.

## 3. Windows MCP — referência para a integração direta

Baixe manualmente a distribuição standalone adequada à arquitetura do seu PC em [Windows MCP Releases](https://github.com/sbroenne/mcp-windows/releases). Verifique procedência, versão, licença e integridade antes de extrair. Siga [a instalação oficial](https://windowsmcpserver.dev/installation/).

Com OpenClaw CLI configurado, registre o executável extraído:

```powershell
.\integracoes\registrar-windows-mcp.ps1 -ServerExe "C:\Tools\windows-mcp\Sbroenne.WindowsMcp.exe"
```

O script usa os comandos MCP documentados do OpenClaw para adicionar o servidor, solicitar aprovação e verificar conexão. Revise as permissões do agente antes de utilizar, pois o Windows MCP pode operar aplicativos e ler a tela. O desktop precisa estar desbloqueado para interações gráficas. Este script experimental depende do OpenClaw e não faz parte da instalação atual. A próxima integração deve ligar as ferramentas selecionadas do Windows MCP diretamente ao executor Luna, sem agentes de IA intermediários.

## 4. Servidor Luna MCP local — opcional para desenvolvimento

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r integracoes\requirements.txt
```

No cliente MCP, configure transporte stdio, executável Python absoluto da venv e argumento com caminho absoluto de integracoes/luna_status_mcp.py. A ferramenta luna_status não executa comandos nem acessa arquivos. Não publique o servidor na internet.

## Prioridades desta fase

1. Conectar ChatGPT Web à fila privada e validar ida e volta no Windows.
2. Painel local, histórico, diagnóstico e parada de emergência.
3. Consultas de arquivos e projetos explicitamente autorizados.
4. Integração direta com ferramentas selecionadas do Windows MCP para tela e interação gráfica, com permissões e consentimento adequados.
5. Avaliar MCP remoto autenticado compatível com o ChatGPT Web, sem expor o computador diretamente.

Claude e Codex não fazem parte do plano atual. A integração direta por MCP remoto ainda não foi implementada.

## Segurança e limites

- Fila obrigatoriamente privada, separada do código; origem e JSON estritos, sem shell remoto arbitrário.
- Status e consultas cadastradas são automáticos. Abertura exige confirmação local ou pré-autorização explícita em modo remoto restrito. OpenClaw e publicação da resposta bruta exigem consentimento local.
- SQLite local impede reexecução da mesma issue; falhas após reivindicação não são reexecutadas automaticamente.
- Não há acesso a arquivos, captura de tela ou controle de teclado exposto pela fila nesta versão.
- O usuário deve revisar e restringir as ferramentas e agentes do OpenClaw; a Luna não é um sandbox.
- Não publique tokens, logs, capturas ou informações pessoais; revogue o acesso GitHub se necessário.
- Ctrl+C encerra a ponte; não cancela subprocessos externos já iniciados. Não altere a visibilidade da fila enquanto o agente estiver ativo.
- Dependências externas não foram copiadas nem vendorizadas. São instalações independentes; suas licenças e requisitos continuam aplicáveis.

## Testes

`py -3 -m unittest discover -s tests -v`

A suíte inclui validação de origem, rejeição de comandos arbitrários, JSON inválido, reexecução, repositórios públicos, alteração de identidade da fila, expiração e permissões do modo remoto. GitHub Actions foi configurado para testar em Linux e Windows. Nenhum teste de integração real com o PC foi realizado ainda.
