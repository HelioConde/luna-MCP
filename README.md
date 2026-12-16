# LUNA MCP — v0.3

Executor pessoal para Windows, inspirado no JARVIS. O ChatGPT Web é a única interface de IA desta fase. Claude, Codex, OpenClaw e outras IAs não são necessários nem aceitos no protocolo ativo.

## Arquitetura

ChatGPT Web → repositório privado de controle no GitHub → Luna no Windows → ferramentas locais autorizadas.

A comunicação usa o conector GitHub e Issues. Não é uma integração MCP remota direta do ChatGPT. O servidor MCP local de status continua opcional, para desenvolvimento. A compatibilidade da integração direta com ChatGPT Web depende dos recursos da conta e ainda não foi validada.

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
- ONLINE significa consulta recente à fila privada concluída pelo processo deste painel; não comprova que a solicitação do ChatGPT foi executada.
- Configuração: abre o JSON local. Alterações exigem reiniciar a ponte.
- Histórico local: mostra horário UTC, issue, ação e etapa (claimed, handled, reported). Reported significa resposta publicada e issue fechada, não que a operação solicitada tenha sido bem-sucedida. O histórico não registra conteúdo dos pedidos ou respostas.
- Parada de emergência: cria marcador STOP persistente e encerra o processo iniciado pelo painel. Outras instâncias atualizadas conferem esse marcador antes de executar novas operações. Não desfaz operações já iniciadas, não fecha aplicativos externos e não garante cancelamento de uma solicitação de rede em andamento.
- Para liberar a parada, use Iniciar ponte e confirme. Se houver outra instância, encerre-a antes.

Os dados ficam em %LOCALAPPDATA%\LunaMCP. A ponte usa um bloqueio de processo e o SQLite impede reivindicar a mesma issue duas vezes. Se uma tarefa for interrompida depois da reivindicação, analise antes de enviar nova issue. Não há reinício automático ou serviço oculto.

## Ferramentas disponíveis ao ChatGPT

Crie issues na fila privada com título LUNA e corpo JSON sem cercas de código:

| Ação | Corpo |
|---|---|
| Status | `{"v":1,"action":"status"}` |
| Capacidades | `{"v":1,"action":"capabilities"}` |
| Projeto Git | `{"v":1,"action":"project_status","project":"jogo"}` |
| Abrir aplicativo | `{"v":1,"action":"open_app","app":"notepad"}` |

A resposta LUNA RESULT aparece nos comentários. Consulte-a em nova solicitação ao ChatGPT. A fila é consultada aproximadamente a cada 20 segundos, mais a latência de rede. Não há retorno automático garantido na mesma conversa.

Para cadastrar projetos e aplicativos, edite o JSON local. Exemplo de campos adicionais (preserve os outros):

```json
{
  "projects": {"jogo": "D:\\Projetos\\Jogo"},
  "unattended_apps": []
}
```

A consulta Git informa somente contagem de alterações rastreadas; não inclui nomes, conteúdo, arquivos não rastreados ou submódulos. Para permitir abertura remota, inclua explicitamente o alias cadastrado em apps na lista unattended_apps. Não cadastre interpretadores, instaladores, gerenciadores de credenciais nem programas que executem ações sensíveis ao iniciar. Aberturas expiram 15 minutos após criação da issue. O modo interativo iniciar.bat exige confirmação local para abrir aplicativos.

## Segurança

Fila privada obrigatória, identificação de autor, formato JSON estrito, lista de ações e aliases autorizados, sem shell remoto livre. A fila é dedicada, somente os 100 pedidos abertos mais recentes são consultados. Não adicione colaboradores não confiáveis e não publique credenciais ou dados pessoais. Não exponha portas do PC diretamente à internet. O conector deve criar issues com a identidade autorizada; valide isso no primeiro teste real.

## Projetos de referência

- [Windows MCP](https://github.com/sbroenne/mcp-windows): referência para futura integração direta de tela e interação gráfica, com consentimento e limites.
- [OpenClaw](https://github.com/openclaw/openclaw): referência histórica, não instalar nesta fase. O antigo script experimental integracoes/registrar-windows-mcp.ps1 não integra o fluxo atual. O adaptador de IA foi retirado da ponte ativa na v0.3 e permanece apenas no histórico Git.

Nenhuma biblioteca externa desses projetos foi incorporada nesta versão.

## Roadmap

- [x] Ponte restrita e consultas básicas.
- [x] Painel local, histórico e parada persistente.
- [ ] Validar comunicação real ChatGPT Web ↔ Windows do usuário.
- [ ] Integração direta com Windows MCP para visão e ações gráficas autorizadas.
- [ ] Consultas e edição de arquivos explicitamente permitidos.
- [ ] Avaliar transporte MCP remoto autenticado compatível com a conta.
- [ ] Inicialização automática opcional, visível e revogável.

## Testes

`py -3 -m unittest discover -s tests -v`

GitHub Actions compila os módulos e executa a suíte em Windows e Linux. A interface Tkinter e a comunicação com o PC real ainda requerem testes manuais. Consulte [o guia ChatGPT](docs/CHATGPT.md).
