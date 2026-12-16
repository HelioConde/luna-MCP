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

1. **Túnel (Tailscale Funnel, ver abaixo) + OAuth embutido na Luna (escolhida).** A Luna é o próprio servidor de autorização, com consentimento no painel. Sem conta de terceiros para o login, segue o modelo de autorização local do projeto. Custo: implementar o provider OAuth (registro, código, PKCE, tokens) e testes.
2. **Túnel + Cloudflare Access como provedor OAuth.** Menos código, mas depende de conta Zero Trust, domínio e configuração externa; o consentimento sai do PC e vai para o painel da Cloudflare. Descartada por fugir da autorização local.
3. **Sem autenticação com URL secreta.** Descartada: viola o anti-objetivo principal.

Escolha: abordagem 1, aprovada pelo usuário em 16/12/2026.

## Desenho

### Peças

- `luna_remote_auth.py` (raiz, sem dependências externas, testável): estado e regras OAuth de usuário único.
- `integracoes/luna_remote_mcp.py`: servidor MCP Streamable HTTP em `127.0.0.1` (porta configurável, padrão 8765), reutilizando as ferramentas do servidor stdio e plugando o provider de `luna_remote_auth`.
- Túnel: a Luna liga o Tailscale Funnel só enquanto a opção estiver ligada, e o desliga ao revogar.
- Painel: nova linha **"ChatGPT direto (MCP remoto)"** com estado, URL pública para copiar e, quando houver pedido, o código e o botão **Autorizar**.

### Processos (decisão do Claude)

- O painel inicia `integracoes/luna_remote_mcp.py` como processo filho ao ligar a opção; o painel liga/desliga o Funnel.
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

### Túnel (Tailscale Funnel — decisão do usuário em 16/12/2026)

O túnel rápido da Cloudflare (trycloudflare) falhou em 16/12/2026 com erro 1016 (nome público nunca criado) e a conta Cloudflare do usuário não tem domínio. Trocado por Tailscale Funnel, já instalado e logado neste PC.

- URL fixa: `https://<DNSName de tailscale status --json>/mcp` (hoje `https://conde.tailbb8698.ts.net/mcp`). O conector do ChatGPT é criado uma vez e reaproveitado.
- Ligar: `tailscale funnel --bg PORTA`. Desligar: `tailscale funnel --https=443 off`. Tailscale roda como serviço do Windows; a Luna não mantém processo filho de túnel.
- Binário em caminho fixo `%ProgramFiles%\Tailscale\tailscale.exe` (pasta protegida por administrador). Sem pin de SHA-256: o Tailscale se atualiza sozinho e quebraria o hash a cada versão (decisão do Claude, substitui a regra do `cloudflared`).
- Falha fechada: como o Funnel é persistente no serviço, o painel desliga o Funnel ao iniciar, ao desligar a opção, ao sair, na parada de emergência e na atualização. Se a Luna travar com Funnel ligado e o servidor fora, o público recebe 502 (nada exposto); se o servidor estiver vivo, o lease vencido (45 s) já revoga tokens.
- Recusa ativar se o Funnel da porta 443 já estiver em uso por outra configuração do usuário.

### Resultados do protótipo (16/12/2026)

- Conta do usuário aceita conector MCP personalizado com OAuth, em Configurações → Plugins (sem Developer mode); `luna_ping` chamado com sucesso pelo ChatGPT Web.
- `redirect_uri` real: `https://chatgpt.com/connector/oauth/<id>` → allowlist por host `chatgpt.com` (caminho varia).
- ChatGPT envia `resource=https://…/mcp` → usar `validate_token_resource=True`.
- ChatGPT consulta `/.well-known/openid-configuration` (404 é aceito) e registra o cliente com nome `ChatGPT`.
- Robôs varreram o endereço público minutos depois de abrir (`.env`, `.git/config`, painéis admin): confirma que nenhuma rota além das do MCP/OAuth deve existir e que a aprovação no painel é obrigatória.
- `mcp` 1.30.0 (dentro de `>=1.9,<2`) tem tudo o que é preciso; não subir para 2.x nesta versão.

## Testes

- Unitários para `luna_remote_auth`: allowlist de redirect, PKCE, uso único e expiração de código, expiração de pedido, limite de 8 h, refresh, revogação limpa tudo, nada sobrevive a novo `pid`.
- Servidor HTTP: rota protegida responde 401 sem token e 200 com token válido (cliente de teste local, sem túnel).
- CI compila os novos módulos em Windows e Linux.
- Validação real (pendente, manual): conectar pelo ChatGPT Web na conta do usuário.

## Decisões deixadas ao implementador

- Estrutura interna do provider e formato do arquivo de estado (seguir o estilo de `luna_graphics`/`luna_workspace`).
- Texto exato do painel e da página de autorização.
