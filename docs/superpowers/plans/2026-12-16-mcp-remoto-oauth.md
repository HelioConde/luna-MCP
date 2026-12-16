# MCP remoto autenticado (v0.15) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ChatGPT Web conecta direto na Luna por MCP Streamable HTTP via Tailscale Funnel, com OAuth próprio e um clique de aprovação no painel, expondo só as 4 ferramentas de leitura existentes.

**Architecture:** Regras e estado OAuth puros em `luna_remote_auth.py` (arquivos JSON no diretório de estado, sem dependência de `mcp`, padrão de `luna_graphics.py`). `integracoes/luna_remote_mcp.py` adapta essas regras ao `OAuthAuthorizationServerProvider` do SDK e serve o FastMCP em `127.0.0.1:8765`. `luna_remote_tunnel.py` liga/desliga o Funnel. O painel concede, renova (lease), aprova pedidos, inicia/encerra o servidor e o Funnel.

**Tech Stack:** Python 3.11+, `mcp>=1.9,<2` (testado com 1.30.0), Starlette/httpx (vêm com `mcp`), Tkinter, Tailscale CLI, unittest.

**Spec:** `docs/superpowers/specs/2026-12-16-mcp-remoto-oauth-design.md`

## Global Constraints

- Canal desligado por padrão; nada é restaurado após reinício, atualização, parada de emergência ou falha.
- Servidor escuta só em `127.0.0.1`, porta `8765`. Nenhuma rota além de OAuth (`/.well-known/*`, `/register`, `/authorize`, `/token`, `/revoke`), `/mcp` e `/luna/wait`.
- `redirect_uri` aceito só se `https` e host exatamente `chatgpt.com` ou `chat.openai.com`.
- PKCE S256 obrigatório (o SDK já exige). Código de autorização: 60 s, uso único. Pedido pendente: 180 s, uso único, um por vez.
- Access token: 3600 s, limitado ao fim da sessão. Sessão: máximo 8 h (`28800` s). Lease do painel: 45 s, renovação a cada 10 s.
- Um cliente aprovado por vez; nova aprovação revoga tokens anteriores. Clientes não aprovados expiram em 600 s; no máximo 5 guardados.
- Tokens e códigos guardados só como SHA-256 hex; nunca em log, status ou UI.
- `validate_token_resource=True`; resource = `<public_url>/mcp`.
- Tailscale em `%ProgramFiles%\Tailscale\tailscale.exe`, sem pin de hash.
- Sem PIN: aprovação é um clique em Autorizar no painel.
- Textos de UI em português sem acento, como o resto do painel. Versão `0.15.0`.

## Review Focus

1. Painel fechado ou travado com o ChatGPT conectado → em até 45 s `load_access_token` recusa e o servidor encerra (teste em Task 1 e Task 3).
2. Conector recriado no ChatGPT (novo registro + nova aprovação) → tokens do cliente anterior deixam de valer (Task 1).
3. Tailscale ausente, deslogado ou Funnel 443 já usado por outra config → ativação recusada com mensagem, nada exposto (Task 2 e Task 4).
4. Estado velho de uma execução que caiu (arquivos de sessão/tokens no disco) → ao iniciar o painel tudo é revogado, Funnel desligado; token antigo recusado porque a sessão mudou (Task 1 e Task 4).
5. Robôs em rotas desconhecidas e registro com `redirect_uri` fora da allowlist → 404 sem conteúdo e 400 no registro (Task 1 e Task 3).

---

### Task 1: Regras OAuth e sessão (`luna_remote_auth.py`)

**Files:**
- Create: `luna_remote_auth.py`
- Test: `tests/test_remote_auth.py`

**Interfaces:**
- Consumes: `luna_history.stopped`, `luna_history.update_paused`, `luna_workspace.panel_alive(pid) -> bool`.
- Produces (tudo com `now: float | None = None` como último parâmetro, padrão `time.time()`):
  - Constantes: `PORT = 8765`, `MAX_SESSION = 28800`, `PANEL_LEASE = 45`, `RENEW_EVERY = 10`, `ACCESS_TTL = 3600`, `CODE_TTL = 60`, `PENDING_TTL = 180`, `CLIENT_TTL = 600`, `MAX_CLIENTS = 5`, `REDIRECT_HOSTS = ("chatgpt.com", "chat.openai.com")`.
  - `class RemoteAuthError(ValueError)`.
  - `grant(state, bridge_pid: int, public_url: str, now=None) -> dict` — grava `REMOTE_MCP_SESSION.json` `{id (32 hex), pid, panel_pid=os.getpid(), issued, heartbeat, deadline=issued+MAX_SESSION, public_url}` e apaga `REMOTE_MCP_AUTH.json`. Recusa (`RemoteAuthError`) se parada/manutenção ou `public_url` não começa com `https://`.
  - `active(state, now=None) -> dict | None` — valida como `luna_graphics.active`, sem receber pid: `pid` e `panel_pid` vivos (`panel_alive`), lease, deadline, tipos, sem parada/manutenção.
  - `renew(state, now=None) -> dict | None`.
  - `revoke(state) -> None` — apaga os dois arquivos.
  - `register_client(state, client: dict, now=None) -> None` — `client` é o JSON do SDK (`client_id`, `redirect_uris`, `client_name`…). Recusa redirect fora da allowlist. Poda não aprovados com mais de `CLIENT_TTL`; acima de `MAX_CLIENTS` descarta o mais antigo não aprovado.
  - `get_client(state, client_id, now=None) -> dict | None`.
  - `start_authorization(state, client_id, params: dict, now=None) -> str` — `params` = `{redirect_uri, state, code_challenge, redirect_uri_provided_explicitly, scopes, resource}`; devolve `request_id`; substitui pendente anterior.
  - `pending(state, now=None) -> dict | None` — `{id, client_name, created}` para o painel.
  - `decide(state, request_id, approve: bool, now=None) -> None`.
  - `poll_authorization(state, request_id, now=None) -> tuple[str, dict | None]` — `("waiting", None)`, `("denied", None)`, `("expired", None)` ou `("approved", {"code": str, "params": dict})`; o código só é devolvido uma vez.
  - `load_code(state, client_id, code, now=None) -> dict | None` — `{client_id, params, expires_at}`.
  - `issue_tokens(state, client_id, code=None, refresh=None, scopes=None, now=None) -> dict` — consome `code` ou gira `refresh`; devolve `{access_token, refresh_token, expires_in, scope}`; revoga tokens de outros clientes; marca cliente como aprovado; grava `session` id em cada token.
  - `load_access(state, token, now=None) -> dict | None` — `{client_id, scopes, expires_at, resource}`; `None` se sessão inativa ou `session` diferente da atual.
  - `load_refresh(state, client_id, token, now=None) -> dict | None`.
  - `revoke_token(state, token) -> None`.
  - `log_event(state, kind: str, detail: str = "") -> None` — acrescenta `{"utc", "kind", "detail"}` em `REMOTE_MCP_LOG.jsonl` (sem tokens nem conteúdo de arquivo). Usado nos eventos `register`, `pending`, `approved`, `denied`, `tool:<nome>`.

- [ ] **Step 1: Write the failing tests** em `tests/test_remote_auth.py` (mesmo `setUp` de `tests/test_graphics.py`: estado temporário, `patch.object(remote.workspace, "panel_alive", return_value=True)`):

```python
def test_grant_requires_https_and_no_stop(self):
    with self.assertRaises(remote.RemoteAuthError):
        remote.grant(self.state, self.pid, "http://x.ts.net", now=1000)
    set_stop(self.state)
    with self.assertRaises(remote.RemoteAuthError):
        remote.grant(self.state, self.pid, URL, now=1000)

def test_redirect_allowlist(self):
    remote.register_client(self.state, client("a", "https://chatgpt.com/connector/oauth/X"), now=1000)
    for bad in ("http://chatgpt.com/cb", "https://evil.com/cb", "https://chatgpt.com.evil.com/cb"):
        with self.assertRaises(remote.RemoteAuthError):
            remote.register_client(self.state, client("b", bad), now=1000)

def test_full_flow_single_use(self):
    rid = self.start("a", now=1000)
    self.assertEqual(remote.poll_authorization(self.state, rid, now=1001), ("waiting", None))
    remote.decide(self.state, rid, True, now=1002)
    status, got = remote.poll_authorization(self.state, rid, now=1003)
    self.assertEqual(status, "approved")
    self.assertEqual(remote.poll_authorization(self.state, rid, now=1004)[0], "expired")
    tok = remote.issue_tokens(self.state, "a", code=got["code"], now=1005)
    self.assertIsNone(remote.load_code(self.state, "a", got["code"], now=1006))
    self.assertEqual(remote.load_access(self.state, tok["access_token"], now=1006)["client_id"], "a")

def test_pending_and_code_expire(self):  # 181 s e 61 s
def test_denied(self):  # decide(False) -> ("denied", None)
def test_new_pending_replaces_old(self):  # segundo start -> primeiro vira "expired"
def test_new_client_approval_revokes_previous_tokens(self):  # Review Focus 2
def test_access_expires_at_session_deadline(self):  # grant em 1000, load em 1000+28800 -> None; expires_in <= deadline-now
def test_lease_expiry_kills_tokens(self):  # sem renew, now=1000+45 -> load_access None  (Review Focus 1)
def test_new_session_rejects_old_tokens(self):  # grant de novo -> token antigo None (Review Focus 4)
def test_revoke_clears_everything(self):  # revoke -> active None, get_client None, load_access None
def test_refresh_rotates(self):  # refresh antigo deixa de valer após issue_tokens(refresh=...)
def test_client_cap_and_ttl(self):  # 6 registros -> 5 guardados; não aprovado some após 601 s
def test_tokens_stored_hashed(self):  # access_token não aparece em REMOTE_MCP_AUTH.json
```

- [ ] **Step 2: Run** `py -3 -m unittest tests.test_remote_auth -v` — Expected: FAIL (`ModuleNotFoundError: luna_remote_auth`).
- [ ] **Step 3: Implement** `luna_remote_auth.py` com as interfaces acima. Persistência com escrita atômica igual a `luna_graphics._save` (tempfile + `os.replace`). Chaves de token/código = `hashlib.sha256(token.encode()).hexdigest()`; segredos com `secrets.token_urlsafe(32)`.
- [ ] **Step 4: Run** `py -3 -m unittest tests.test_remote_auth -v` — Expected: PASS. Depois `py -3 -m unittest discover -s tests` — Expected: OK.
- [ ] **Step 5: Commit**

```bash
git add luna_remote_auth.py tests/test_remote_auth.py
git commit -m "feat(v0.15): single-user OAuth rules and panel-leased session for remote MCP"
```

### Task 2: Controle do Funnel (`luna_remote_tunnel.py`)

**Files:**
- Create: `luna_remote_tunnel.py`
- Test: `tests/test_remote_tunnel.py`

**Interfaces:**
- Produces:
  - `TAILSCALE = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"`
  - `class TunnelError(RuntimeError)`.
  - `public_url() -> str` — `tailscale status --json`; exige `BackendState == "Running"` e `Self.DNSName`; devolve `"https://" + DNSName.rstrip(".")`. Senão `TunnelError("Tailscale nao instalado ou nao conectado.")`.
  - `enable(port: int) -> None` — recusa com `TunnelError` se `tailscale funnel status --json` mostra configuração existente que não seja proxy para `http://127.0.0.1:<port>`; depois `tailscale funnel --bg <port>`.
  - `disable() -> None` — `tailscale funnel --https=443 off`; nunca levanta (falha silenciosa: só desligamento).
  - Todos com `subprocess.run(..., capture_output=True, text=True, timeout=20, creationflags=CREATE_NO_WINDOW no Windows)`.

- [ ] **Step 1: Write the failing tests** (mock de `subprocess.run` e `TAILSCALE.exists`):

```python
def test_public_url_from_status(self):  # DNSName "conde.tailbb8698.ts.net." -> "https://conde.tailbb8698.ts.net"
def test_public_url_refuses_logged_out(self):  # BackendState "NeedsLogin" -> TunnelError
def test_public_url_refuses_missing_binary(self):  # exists False -> TunnelError, run não chamado
def test_enable_refuses_foreign_funnel(self):  # status com proxy para :3000 -> TunnelError, "--bg" nunca chamado
def test_enable_runs_bg(self):  # status vazio -> run chamado com [TAILSCALE, "funnel", "--bg", "8765"]
def test_disable_never_raises(self):  # run levanta OSError -> disable() retorna None
```

- [ ] **Step 2: Run** `py -3 -m unittest tests.test_remote_tunnel -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `luna_remote_tunnel.py`. Formato do `funnel status --json` real: confira uma vez com `tailscale funnel status --json` (com Funnel desligado é `{}`); o teste de proxy estrangeiro usa o formato observado.
- [ ] **Step 4: Run** os testes — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(v0.15): Tailscale Funnel control with fail-closed disable"` (só os dois arquivos).

### Task 3: Servidor MCP remoto (`integracoes/luna_remote_mcp.py`)

**Files:**
- Create: `integracoes/luna_remote_mcp.py`
- Modify: `integracoes/luna_direct_mcp.py` (`luna_status` ganha `remote_mcp_active`)
- Modify: `.github/workflows/tests.yml` (instalar `integracoes/requirements.txt` antes dos testes; adicionar os 3 novos módulos ao `compileall`)
- Test: `tests/test_remote_mcp.py`

**Interfaces:**
- Consumes: todo o Task 1; `luna_direct_mcp.luna_status`, `luna_transfer_info`, `luna_read_file_chunk`, `luna_view_approved_image`.
- Produces:
  - `class LunaAuthProvider` (implementa os 9 métodos de `OAuthAuthorizationServerProvider`, convertendo para `AuthorizationCode`/`AccessToken`/`RefreshToken`/`OAuthToken` do SDK; `authorize` chama `start_authorization` e devolve `f"{public_url}/luna/wait?r={request_id}"`).
  - `build(state: Path, session: dict) -> FastMCP` — FastMCP com `auth_server_provider=LunaAuthProvider(state)`, `AuthSettings(issuer_url=public_url, resource_server_url=public_url + "/mcp", validate_token_resource=True, client_registration_options=ClientRegistrationOptions(enabled=True), revocation_options=RevocationOptions(enabled=True))`, `host="127.0.0.1"`, `port=PORT`, `transport_security` com `allowed_hosts=[host_publico, "127.0.0.1:8765"]` e `allowed_origins=[public_url, "https://chatgpt.com", "https://chat.openai.com"]`; registra as 4 ferramentas via `add_tool` envolvidas para chamar `log_event(state, "tool:<nome>")`; rota `/luna/wait`.
  - `/luna/wait` (GET): `poll_authorization`; `waiting` → HTML curto "Aguardando aprovacao no PC (painel da Luna)" com `<meta http-equiv=refresh content=2>`; `approved` → 302 para `construct_redirect_uri(redirect_uri, code=..., state=...)`; `denied`/`expired` → 403 com texto curto.
  - `main() -> int` — lê sessão com `remote.active(STATE)`; sem sessão sai com código 2; sobe `uvicorn` via `build(...).run("streamable-http")`; thread vigia a cada 1 s: `remote.active(STATE)` `None` → `remote.revoke(STATE)` e `os._exit(0)`.

- [ ] **Step 1: Write the failing tests** com `starlette.testclient.TestClient(build(state, session).streamable_http_app(), base_url=URL)` dentro de `with` (o lifespan inicia o session manager). Testes:

```python
def test_mcp_without_token_is_401(self)
def test_unknown_paths_404(self):  # "/.env", "/.git/config", "/" -> 404  (Review Focus 5)
def test_register_rejects_foreign_redirect(self):  # 400  (Review Focus 5)
def test_flow_with_panel_approval(self):
    # register -> /authorize -> Location /luna/wait?r=... -> GET wait = 200 "Aguardando"
    # remote.decide(state, rid, True) -> GET wait = 302 com code e state
    # /token com PKCE -> 200; initialize + tools/list com Bearer -> 200 e 4 ferramentas
def test_denied_wait_page_403(self)
def test_foreign_host_header_421(self)
def test_token_for_other_resource_rejected(self):  # issue_tokens com resource diferente -> 401
def test_session_revoked_mid_use(self):  # remote.revoke depois do token -> /mcp 401  (Review Focus 1)
```

Pule a classe com `@unittest.skipUnless(importlib.util.find_spec("mcp"), "mcp not installed")` para rodar localmente sem `.venv`; o CI instala.
- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m unittest tests.test_remote_mcp -v` — Expected: FAIL (módulo não existe).
- [ ] **Step 3: Implement** `integracoes/luna_remote_mcp.py`, `remote_mcp_active` em `luna_direct_mcp.luna_status`, e o CI (`- run: python -m pip install -r integracoes/requirements.txt` antes do `compileall`; `luna_remote_auth.py luna_remote_tunnel.py` no `compileall`).
- [ ] **Step 4: Run** `.venv\Scripts\python.exe -m unittest discover -s tests` — Expected: OK, incluindo os testes antigos.
- [ ] **Step 5: Commit** `git commit -m "feat(v0.15): OAuth-protected Streamable HTTP MCP server with panel-approved consent"` (arquivos do task).

### Task 4: Painel, ponte e status

**Files:**
- Modify: `luna_dashboard.py` (nova linha, toggle, aprovação, renovação, revogação no início/fechar/parada/atualização, versão `v0.15`)
- Modify: `luna_bridge.py` (`VERSION = "0.15.0"`, docstring, `status` com `"remote_mcp_active": bool(remote.active(state))`, `remote.revoke(STATE)` no `finally`)
- Test: `tests/test_remote_panel.py`

**Interfaces:**
- Consumes: Task 1 (`grant`, `renew`, `revoke`, `active`, `pending`, `decide`, `PORT`), Task 2 (`public_url`, `enable`, `disable`, `TunnelError`).
- Produces: métodos do painel `toggle_remote()`, `approve_remote(approve: bool)`, `stop_remote()`; atributo `self.remote_proc: subprocess.Popen | None`.

Comportamento:
- Linha nova abaixo de "Controle total da tela": `Checkbutton` "ChatGPT direto (MCP remoto)", `Label` de estado, botões "Autorizar" e "Recusar" (desabilitados sem pedido), botão "Copiar URL".
- `toggle_remote()` ligando: exige ponte rodando, sem manutenção/parada (mesmas condições de `toggle_graphics`); `askyesno` explicando: URL pública, só leitura, cada conexão exige Autorizar, máx. 8 h, desligar/fechar revoga. Então `url = tunnel.public_url()`; `remote.grant(STATE, self.worker.pid, url)`; `self.remote_proc = subprocess.Popen([python_do_venv_ou_sys.executable, "integracoes/luna_remote_mcp.py"], creationflags=CREATE_NO_WINDOW)`; `tunnel.enable(remote.PORT)`. Qualquer erro → `stop_remote()` e `messagebox.showerror` com a mensagem.
- `stop_remote()`: `remote.revoke(STATE)`, `tunnel.disable()`, `terminate()` + `wait(5)` do processo (se vivo), `self.remote_proc = None`.
- Chamado em: `__init__` (antes de qualquer coisa, fail-closed para estado velho), desmarcar, `close`, `stop` (parada de emergência), `launch_update` (junto do `graphics.revoke`).
- Ciclo periódico (onde hoje renova graphics): `remote.renew(STATE)`; se `None` e a caixa estava marcada → `stop_remote()`; se processo morreu → `stop_remote()`; texto: `"ATIVO | <url>/mcp | Restam <h>h<mm>"` ou `"Desativado | Somente leitura | Requer Autorizar a cada conexao"`; `remote.pending(STATE)` habilita Autorizar/Recusar e mostra `"Pedido de conexao: <client_name>"`.
- `approve_remote(approve)`: `remote.decide(STATE, pending["id"], approve)`.

- [ ] **Step 1: Write the failing tests** (instanciar o painel como em `tests/test_graphics.py`, com `patch` de `tunnel`, `subprocess.Popen` e `messagebox`):

```python
def test_init_revokes_stale_state_and_disables_funnel(self)  # Review Focus 4
def test_toggle_on_grants_spawns_and_enables(self)
def test_toggle_refuses_when_tailscale_missing(self):  # TunnelError -> sem grant, Popen não chamado, showerror  (Review Focus 3)
def test_enable_failure_rolls_back(self):  # enable levanta -> revoke + disable + terminate
def test_close_stop_and_update_call_stop_remote(self)
def test_approve_and_deny_call_decide(self)
def test_bridge_status_reports_remote_flag(self)  # chama a função de status da ponte e confere a chave booleana
```

- [ ] **Step 2: Run** `py -3 -m unittest tests.test_remote_panel -v` — Expected: FAIL.
- [ ] **Step 3: Implement** em `luna_dashboard.py` e `luna_bridge.py` seguindo os pontos acima e o estilo de `toggle_graphics`.
- [ ] **Step 4: Run** `py -3 -m unittest discover -s tests` — Expected: OK.
- [ ] **Step 5: Commit** `git commit -m "feat(v0.15): panel toggle, one-click approval and fail-closed revocation for remote MCP"`.

### Task 5: Documentação e validação real

**Files:**
- Modify: `README.md` (título `v0.15`, seção "Atualizacao v0.15 — ChatGPT direto (MCP remoto)", roadmap: marcar "Avaliar transporte MCP remoto autenticado" como feito com "validação real pendente" até o Step 3), `docs/CHATGPT.md` (seção v0.15: criar o plugin em Configurações → Plugins, URL `https://<maquina>.ts.net/mcp`, OAuth, Autorizar no painel, só leitura, limites e revogação), `integracoes/requirements.txt` (sem mudança se `mcp>=1.9,<2` continua válido).

- [ ] **Step 1: Escrever a documentação** com os limites do Global Constraints e o aviso de que robôs varrem o endereço público.
- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m unittest discover -s tests` — Expected: OK.
- [ ] **Step 3: Validação real (usuário + Claude):** painel → ligar "ChatGPT direto" → ChatGPT (plugin já criado com a mesma URL; reconectar) → página "Aguardando" → Autorizar no painel → pedir `luna_status` no ChatGPT → desmarcar → confirmar no ChatGPT que falha e `curl https://<maquina>.ts.net/mcp` não responde. Registrar o resultado no README.
- [ ] **Step 4: Commit** `git commit -m "docs(v0.15): remote MCP setup, limits and real Windows validation"`.
