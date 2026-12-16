# ChatGPT Web — protocolo Luna v0.4

ChatGPT é a única IA. Não instale Claude, Codex ou OpenClaw.

1. Crie uma fila privada separada (por exemplo luna-control) e habilite Issues.
2. Autorize o conector GitHub do ChatGPT a ler e criar issues e comentários.
3. Execute configurar.ps1, diagnostico.bat e painel.bat no Windows. Inicie a ponte.
4. No ChatGPT, peça: "Crie uma issue na minha fila privada com título LUNA e corpo JSON exatamente {"v":1,"action":"status"}. Depois consulte os comentários quando eu pedir."
5. O agente local valida autor e formato, publica LUNA RESULT e fecha a issue. Não existe retorno automático garantido na mesma conversa. Se a issue não for processada, confira autor, ID, visibilidade, permissões e logs.
6. Para capacidades: {"v":1,"action":"capabilities"}.
7. Para projeto previamente cadastrado: {"v":1,"action":"project_status","project":"jogo"}.
8. Para abrir app previamente autorizado: {"v":1,"action":"open_app","app":"notepad"}.

9. Para consultar janelas de aplicativos cadastrados no Windows MCP: {"v":1,"action":"window_status"}. Retorna apenas contagens por alias, sem conteúdo ou títulos.

O modo remoto não aceita comandos livres, caminhos, prompts para agentes intermediários, arquivos de terceiros ou controle de tela nesta versão. O usuário configura os aliases localmente. Não inclua dados privados nas issues. Uma issue é reivindicada uma vez; uma tarefa interrompida pode não receber resultado.

Parada de emergência: interrompa pelo painel. O marcador STOP impede iniciar novos trabalhos nas versões atualizadas. Não libera o acesso automaticamente nem cancela operações já iniciadas.

MCP local opcional: integracoes/luna_status_mcp.py é uma ferramenta stdio somente leitura. Não exponha o servidor diretamente na internet. MCP remoto direto com ChatGPT ainda não implementado.

Capturas da tela principal podem ser realizadas localmente pelo painel, após confirmação. Revise e anexe o PNG manualmente ao ChatGPT se desejar; a fila não transporta imagens.
