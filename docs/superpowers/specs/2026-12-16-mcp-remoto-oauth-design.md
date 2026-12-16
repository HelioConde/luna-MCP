# MCP remoto autenticado (v0.15) — design

## Intenção

Permitir que o ChatGPT Web fale direto com a Luna no Windows por MCP, sem esperar a fila de Issues do GitHub (5–10 s por pedido e consulta manual). A fila continua sendo o caminho padrão; o MCP remoto é um canal extra, desligado por padrão, ligado e revogado pelo painel local, no mesmo espírito das outras permissões temporárias.

## Objetivos

- ChatGPT Web adiciona a Luna como conector MCP personalizado (Streamable HTTP, URL pública HTTPS, autenticação OAuth).
- Primeira etapa expõe apenas as ferramentas de leitura que já existem em `integracoes/luna_direct_mcp.py` (`luna_status`, `luna_transfer_info`, `luna_read_file_chunk`, `luna_view_approved_image`).
- Toda conexão nova exige um clique em Autorizar no painel do PC (sem PIN).
- Desligar a opção, parar a Luna, parada de emergência, atualização ou expiração revogam tudo na hora.

## Não-objetivos (nesta etapa)

- Mouse, teclado, edição de arquivos e acesso ampliado pelo MCP remoto (etapa 2, cada um mantendo sua própria autorização local atual).
- Substituir ou remover a fila do GitHub.
- Suporte a outras IAs além do ChatGPT Web.
- Inicialização automática.

## Anti-objetivos (falha mesmo que "funcione")

- Qualquer pessoa que descubra a URL consegue chamar ferramentas.
- Modo "sem autenticação", segredo na URL ou porta aberta no roteador.
- Token que continua válido depois de desligar a opção ou fechar a Luna.
- Permissão restaurada sozinha depois de atualização ou reinício.

## Restrições

- O ChatGPT só aceita URL pública HTTPS e autenticação OAuth ou nenhuma. Logo: túnel + OAuth próprio.
- O plano da conta ChatGPT pode limitar conectores personalizados (fontes divergem; Plus/Pro possivelmente só leitura). Etapa 1 é só leitura justamente para caber nesse limite. **Ainda não confirmado na conta do usuário.**
- Windows, Python 3.11+, sem privilégios elevados. `integracoes/requirements.txt` fixa `mcp>=1.9,<2`; o SDK já traz servidor de autorização embutido (`auth_server_provider=`) e transporte Streamable HTTP.

## Abordagens consideradas

1. **Túnel Cloudflare + OAuth embutido na Luna (escolhida).** A Luna é o próprio servidor de autorização, com consentimento no painel. Sem conta de terceiros para o login, segue o modelo de autorização local do projeto. Custo: implementar o provider OAuth (registro, código, PKCE, tokens) e testes.
2. **Túnel + Cloudflare Access como provedor OAuth.** Menos código, mas depende de conta Zero Trust, domínio e configuração externa; o consentimento sai do PC e vai para o painel da Cloudflare. Descartada por fugir da autorização local.
3. **Sem autenticação com URL secreta.** Descartada: viola o anti-objetivo principal.

Escolha: abordagem 1, aprovada pelo usuário em 16/12/2026.

## Desenho

### Peças

- `luna_remote_auth.py` (raiz, sem dependências externas, testável): estado e regras OAuth de usuário único.
- `integracoes/luna_remote_mcp.py`: servidor MCP Streamable HTTP em `127.0.0.1` (porta configurável, padrão 8765), reutilizando as ferramentas do servidor stdio e plugando o provider de `luna_remote_auth`.
- Túnel: a Luna inicia `cloudflared` como processo filho só enquanto a opção estiver ligada, e o encerra ao revogar.
- Painel: nova linha **"ChatGPT direto (MCP remoto)"** com estado, URL pública para copiar e, quando houver pedido, o código e o botão **Autorizar**.

### Processos (decisão do Claude)

- O painel inicia `integracoes/luna_remote_mcp.py` como processo filho ao ligar a opção; esse processo inicia o `cloudflared` como neto e o encerra ao sair.
- Painel e servidor conversam só por arquivos no diretório de estado (pedido pendente, aprovação, concessão), como `luna_graphics`. O servidor consulta a cada 1 s enquanto um `/authorize` aguarda.
- O painel precisa ficar aberto: ele renova o lease; ao fechar o painel ou ao parar a ponte, o servidor detecta lease vencido em até 45 s, apaga o estado e encerra o túnel. O painel também mata o processo filho ao desligar a opção ou ao sair.

### Várias conexões (decisão do Claude)

- Um cliente aprovado por vez. Uma nova aprovação revoga os tokens do cliente anterior.
- Um pedido pendente por vez. Um novo `/authorize` substitui o pendente anterior (que vira "expirado").
- Registros de cliente sem aprovação expiram em 10 minutos; no máximo 5 guardados.

### Fluxo de conexão

1. Usuário liga "ChatGPT direto" no painel → Luna sobe o servidor local e o túnel, mostra a URL `https://…/mcp`.
2. Usuário cola a URL no ChatGPT (conector personalizado, OAuth).
3. ChatGPT faz registro dinâmico de cliente. Só são aceitos `redirect_uri` HTTPS em hosts do ChatGPT/OpenAI (lista em constante, ex.: `chatgpt.com`, `chat.openai.com`).
4. ChatGPT abre `/authorize` no navegador. A página mostra "aguardando aprovação no PC" (sem PIN nem código para digitar, decisão do usuário em 16/12/2026).
5. O painel mostra o pedido e os botões Autorizar e Recusar: um clique. Pedido expira em 3 minutos, uso único. A aprovação no PC é obrigatória porque a URL é pública e qualquer conta ChatGPT poderia criar um conector apontando para ela.
6. Aprovado → página redireciona com o código de autorização (PKCE S256 obrigatório, validade 60 s, uso único).
7. ChatGPT troca por access token (1 h) e refresh token. A sessão inteira vale no máximo 8 h; depois disso, nova aprovação.

### Revogação e vida útil

- Igual a `luna_graphics`: concessão gravada no diretório de estado com `pid` da ponte e renovação periódica pelo painel (lease); se o painel parar de renovar, tudo expira.
- Desligar a opção, parada de emergência, saída da ponte, atualização ou expiração: apaga tokens, clientes registrados e encerra servidor e túnel. Nada é restaurado na próxima execução/atualização.
- Tokens guardados só como hash (SHA-256); comparação em tempo constante.

### Ferramentas e status

- Etapa 1: as 4 ferramentas de leitura existentes, com as mesmas verificações de oferta local.
- `status` da fila e `luna_status` passam a informar `remote_mcp_active` (booleano), sem URL nem tokens.
- Histórico local registra conexões aprovadas/recusadas e chamadas de ferramenta (nome, horário, resultado), sem conteúdo de arquivo.

### Túnel

- `cloudflared` é binário externo, instalado pelo usuário. Igual a `luna_windows.py` (decisão do Claude): um configurador com confirmação grava caminho e SHA-256 no config local; se o hash não bater (ex.: o `cloudflared` se atualizou), a Luna recusa e o painel pede para rodar o configurador de novo. Sem confiança automática no primeiro uso.
- Modo padrão: túnel rápido (`cloudflared tunnel --url http://127.0.0.1:PORTA`), URL aleatória lida da saída do processo e usada como `issuer_url`. A URL muda a cada ativação, então o conector precisa ser recriado a cada vez.
- Modo opcional: túnel nomeado com domínio próprio (`remote_mcp.tunnel_token` + `remote_mcp.public_url` no config), URL fixa.

## Testes

- Unitários para `luna_remote_auth`: allowlist de redirect, PKCE, uso único e expiração de código, expiração de pedido, limite de 8 h, refresh, revogação limpa tudo, nada sobrevive a novo `pid`.
- Servidor HTTP: rota protegida responde 401 sem token e 200 com token válido (cliente de teste local, sem túnel).
- CI compila os novos módulos em Windows e Linux.
- Validação real (pendente, manual): conectar pelo ChatGPT Web na conta do usuário.

## Decisões deixadas ao implementador

- Estrutura interna do provider e formato do arquivo de estado (seguir o estilo de `luna_graphics`/`luna_workspace`).
- Texto exato do painel e da página de autorização.
- Detalhe de como ler a URL do túnel rápido na saída do `cloudflared`.
