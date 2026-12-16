# ChatGPT Web — fila privada Luna v0.1

A integração GitHub é o transporte disponível para esta versão. O ChatGPT não executa diretamente um servidor MCP local no Windows. O acesso a MCP personalizado e ferramentas de escrita depende do plano e ambiente do ChatGPT.

1. Crie um repositório separado **privado**, por exemplo luna-control, com Issues habilitadas.
2. Autorize o plugin GitHub do ChatGPT para esse repositório, com acesso a issues.
3. Configure e execute o agente local conforme o README.
4. No ChatGPT, peça: "Crie uma issue no meu repositório privado luna-control com título LUNA e corpo JSON exatamente {\"v\":1,\"action\":\"status\"}. Depois consulte os comentários quando eu pedir."
5. O agente consulta a fila a cada 20 segundos, valida a origem e o formato, publica LUNA RESULT e fecha a issue. Leia o comentário em uma nova consulta. Não existe retorno automático garantido na mesma conversa.
6. Para abrir aplicativo cadastrado: {"v":1,"action":"open_app","app":"notepad"}.
7. Para enviar tarefa ao OpenClaw: {"v":1,"action":"ask_openclaw","prompt":"Explique o estado do ambiente de testes."}

Ações de abertura e OpenClaw precisam de aprovação na janela local; a resposta bruta do agente só é publicada após outra confirmação. Status básico funciona sem intervenção. Uma tarefa só é reivindicada uma vez; se houver interrupção, confira os logs e envie uma nova issue somente quando for seguro. Não inclua segredos ou dados pessoais nas issues, mesmo privadas. Não permita colaboradores não confiáveis na fila. A fila processa as 100 issues abertas mais recentes; mantenha-a dedicada e limpa. Ctrl+C interrompe a ponte, mas não cancela ações já iniciadas em aplicativos ou no Gateway.

## MCP local

O arquivo integracoes/luna_status_mcp.py é um servidor MCP stdio somente leitura para clientes locais. Instale o SDK em ambiente virtual e registre o executável Python e o caminho absoluto do arquivo no cliente. Não exponha esse serviço diretamente na internet.
