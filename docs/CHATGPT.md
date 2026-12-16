# ChatGPT Web — protocolo Luna v0.7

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

O protocolo básico (título `LUNA`) não aceita comandos livres, caminhos, prompts para agentes intermediários ou controle de tela. O usuário configura os aliases localmente. Não inclua dados privados nas issues. Uma issue é reivindicada uma vez; uma tarefa interrompida pode não receber resultado.

Parada de emergência: interrompa pelo painel. O marcador STOP impede iniciar novos trabalhos nas versões atualizadas. Não libera o acesso automaticamente nem cancela operações já iniciadas.

MCP local opcional: integracoes/luna_status_mcp.py é uma ferramenta stdio somente leitura. Não exponha o servidor diretamente na internet. MCP remoto direto com ChatGPT ainda não implementado.

Capturas da tela principal podem ser realizadas localmente pelo painel, após confirmação. Revise e anexe o PNG manualmente ao ChatGPT se desejar; a fila não transporta imagens.

## Teste de acesso ampliado (v0.7)

O protocolo `LUNA WORKSPACE` é separado do protocolo básico. Para primeiro teste, escolha no painel uma pasta de teste, sem arquivos pessoais ou segredos, e confirme **Acesso ampliado (1 hora)**. Inicialmente, faça apenas consultas:

1. Peça ao ChatGPT que crie uma issue na fila privada com título exato `LUNA WORKSPACE` e corpo JSON sem cercas: `{"v":1,"action":"workspace_session"}`.
2. Consulte a resposta `LUNA RESULT` e verifique se ela confirma `active: true`. Guarde o identificador retornado apenas para os pedidos da sessão atual.
3. Peça uma listagem, substituindo SESSION pelo identificador recebido: `{"v":1,"action":"workspace_list","session":"SESSION","path":""}`.
4. Desmarque o acesso no painel ao encerrar o teste. Uma sessão expira em uma hora e cada pedido expira em três minutos. Se a solicitação falhar ou expirar, confira a sessão local e leia o resultado antes de tentar novamente.

A pasta autorizada é escolhida no Windows, não pela issue. Pedidos e resultados persistem na fila privada; nunca inclua segredos ou dados pessoais. Antes de editar arquivos, consulte as ações, limites e checagem de SHA-256 no [README](../README.md). Não há terminal remoto livre nem exclusão de arquivos.
