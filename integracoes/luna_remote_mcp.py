"""Remote MCP server for ChatGPT Web (v0.15): Streamable HTTP on 127.0.0.1, OAuth with panel approval.

Started by the panel only while "ChatGPT direto" is on; exits when the panel's lease ends.
"""
import functools
import html
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from mcp.server.auth.provider import (AccessToken, AuthorizationCode, AuthorizeError, RefreshToken,
                                      RegistrationError, TokenError, construct_redirect_uri)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.responses import HTMLResponse, RedirectResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import luna_remote_auth as remote
import luna_remote_tunnel as tunnel
import luna_direct_mcp as direct

STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LunaMCP"
TOOLS = (direct.luna_status, direct.luna_transfer_info, direct.luna_read_file_chunk, direct.luna_view_approved_image)
PAGE = ("<!doctype html><meta charset=utf-8>{refresh}<title>LUNA</title>"
        "<p style='font:18px sans-serif;margin:3em'>{text}</p>")


class LunaAuthProvider:
    """Adapts luna_remote_auth (file-backed, single user) to the SDK provider protocol."""

    def __init__(self, state):
        self.state = state

    async def get_client(self, client_id):
        c = remote.get_client(self.state, client_id)
        return OAuthClientInformationFull.model_validate(c) if c else None

    async def register_client(self, client_info):
        try:
            remote.register_client(self.state, client_info.model_dump(mode="json", exclude_none=True))
        except remote.RemoteAuthError as exc:
            raise RegistrationError("invalid_redirect_uri", str(exc)) from exc

    async def authorize(self, client, params):
        try:
            rid = remote.start_authorization(self.state, client.client_id, {
                "redirect_uri": str(params.redirect_uri), "state": params.state, "scopes": params.scopes or [],
                "code_challenge": params.code_challenge, "resource": params.resource,
                "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly})
        except remote.RemoteAuthError as exc:
            raise AuthorizeError("temporarily_unavailable", str(exc)) from exc
        session = remote.active(self.state)
        return f"{session['public_url']}/luna/wait?r={rid}"

    async def load_authorization_code(self, client, authorization_code):
        rec = remote.load_code(self.state, client.client_id, authorization_code)
        if not rec:
            return None
        p = rec["params"]
        return AuthorizationCode(code=authorization_code, scopes=p["scopes"], expires_at=rec["expires_at"],
                                 client_id=client.client_id, code_challenge=p["code_challenge"],
                                 redirect_uri=p["redirect_uri"], resource=p.get("resource"),
                                 redirect_uri_provided_explicitly=p["redirect_uri_provided_explicitly"])

    def _token(self, client_id, **grant):
        try:
            t = remote.issue_tokens(self.state, client_id, **grant)
        except remote.RemoteAuthError as exc:
            raise TokenError("invalid_grant", str(exc)) from exc
        return OAuthToken(access_token=t["access_token"], token_type="Bearer", expires_in=t["expires_in"],
                          refresh_token=t["refresh_token"], scope=t["scope"])

    async def exchange_authorization_code(self, client, authorization_code):
        return self._token(client.client_id, code=authorization_code.code)

    async def load_refresh_token(self, client, refresh_token):
        rec = remote.load_refresh(self.state, client.client_id, refresh_token)
        return RefreshToken(token=refresh_token, client_id=rec["client_id"], scopes=rec["scopes"],
                            resource=rec.get("resource")) if rec else None

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        return self._token(client.client_id, refresh=refresh_token.token, scopes=scopes or None)

    async def load_access_token(self, token):
        rec = remote.load_access(self.state, token)
        return AccessToken(token=token, client_id=rec["client_id"], scopes=rec["scopes"],
                           expires_at=rec["expires_at"], resource=rec.get("resource")) if rec else None

    async def revoke_token(self, token):
        remote.revoke_token(self.state, token.token)


def _logged(state, fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        remote.log_event(state, "tool:" + fn.__name__)
        return fn(*args, **kwargs)
    return wrapper


def build(state, session):
    public = session["public_url"]
    host = urlparse(public).netloc
    mcp = FastMCP(
        "LUNA",
        auth_server_provider=LunaAuthProvider(state),
        auth=AuthSettings(issuer_url=public, resource_server_url=public + "/mcp", validate_token_resource=True,
                          client_registration_options=ClientRegistrationOptions(enabled=True),
                          revocation_options=RevocationOptions(enabled=True)),
        host="127.0.0.1", port=remote.PORT,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[host, f"127.0.0.1:{remote.PORT}"],
            allowed_origins=[public, "https://chatgpt.com", "https://chat.openai.com"]),
    )
    for fn in TOOLS:
        mcp.add_tool(_logged(state, fn), name=fn.__name__, description=fn.__doc__)

    @mcp.custom_route("/luna/wait", methods=["GET"])
    async def wait(request):
        status, got = remote.poll_authorization(state, request.query_params.get("r", ""))
        if status == "waiting":
            return HTMLResponse(PAGE.format(refresh="<meta http-equiv=refresh content=2>",
                                            text="Aguardando aprovacao no PC (painel da Luna)."))
        if status == "approved":
            p = got["params"]
            return RedirectResponse(construct_redirect_uri(p["redirect_uri"], code=got["code"], state=p["state"]), 302)
        text = "Conexao recusada no PC." if status == "denied" else "Pedido expirado. Conecte de novo pelo ChatGPT."
        return HTMLResponse(PAGE.format(refresh="", text=html.escape(text)), status_code=403)

    return mcp


def watch(state, session_id, sleep=time.sleep, misses_allowed=3):
    """Blocks while our session lives. A single unreadable check (Windows file sharing) is tolerated."""
    misses = 0
    while misses < misses_allowed:
        current = remote.active(state)
        if current and current["id"] != session_id:
            return "replaced"  # a newer session belongs to a newer server: leave it alone
        misses = 0 if current else misses + 1
        sleep(1)
    remote.revoke(state)
    tunnel.disable(remote.PORT)
    return "lost"


def _watchdog(state, session_id):
    watch(state, session_id)
    os._exit(0)


def main():
    session = remote.active(STATE)
    if not session:
        print("Canal remoto nao autorizado no painel.")
        return 2
    threading.Thread(target=_watchdog, args=(STATE, session["id"]), daemon=True).start()
    build(STATE, session).run(transport="streamable-http")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
