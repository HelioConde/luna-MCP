"""Single-user OAuth rules for the optional remote MCP channel (v0.15).

The panel owns the session (grant/renew/revoke) and decisions; only the MCP server
process writes the auth store. Secrets are kept as SHA-256 only.
"""
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import luna_workspace as workspace
from luna_history import stopped, update_paused

PORT = 8765
MAX_SESSION = 28800
PANEL_LEASE = 45
RENEW_EVERY = 10
ACCESS_TTL = 3600
CODE_TTL = 60
PENDING_TTL = 180
CLIENT_TTL = 600
MAX_CLIENTS = 5
SESSION = re.compile(r"[0-9a-f]{32}\Z")
# Exact ChatGPT callback shape; anything else (query, port, dot segments, other paths) is refused.
REDIRECT = re.compile(r"https://(?:chatgpt\.com|chat\.openai\.com)/connector/oauth/([A-Za-z0-9_-]{1,40})\Z")


class RemoteAuthError(ValueError):
    pass


def _file(state, name):
    return Path(state) / name


def _session_file(state):
    return _file(state, "REMOTE_MCP_SESSION.json")


def _auth_file(state):
    return _file(state, "REMOTE_MCP_AUTH.json")


def _clients_file(state):
    """Public client registrations (no secrets): kept across sessions because ChatGPT reuses its client_id."""
    return _file(state, "REMOTE_MCP_CLIENTS.json")


def _clients(state):
    return _read(_clients_file(state)) or {}


def _decision_file(state):
    return _file(state, "REMOTE_MCP_DECISION.json")


def _now(now):
    return time.time() if now is None else now


def _hash(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix="remote-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=True)
        # Windows refuses the replace while the other process (or antivirus) has the file open.
        for attempt in range(5):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05)
    finally:
        Path(temp).unlink(missing_ok=True)


def _read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None


def revoke(state):
    for path in (_session_file(state), _auth_file(state), _decision_file(state)):
        path.unlink(missing_ok=True)


def grant(state, bridge_pid, public_url, now=None):
    """Called only by the panel after the user's explicit consent."""
    if stopped(state) or update_paused(state):
        raise RemoteAuthError("Luna parada ou em manutencao.")
    parsed = urlparse(public_url or "")
    if parsed.scheme != "https" or not parsed.hostname or parsed.path not in ("", "/"):
        raise RemoteAuthError("URL publica invalida.")
    revoke(state)
    now = int(_now(now))
    data = {"id": secrets.token_hex(16), "pid": int(bridge_pid), "panel_pid": os.getpid(),
            "issued": now, "heartbeat": now, "deadline": now + MAX_SESSION,
            "public_url": "https://" + parsed.netloc}
    _save(_session_file(state), data)
    return data


def active(state, now=None):
    if stopped(state) or update_paused(state):
        return None
    now = _now(now)
    v = _read(_session_file(state))
    try:
        if (not v or not isinstance(v.get("id"), str) or not SESSION.fullmatch(v["id"])
                or any(type(v.get(k)) is not int for k in ("pid", "panel_pid", "issued", "heartbeat", "deadline"))
                or v["deadline"] - v["issued"] != MAX_SESSION
                or not v["issued"] <= v["heartbeat"] <= now < v["deadline"]
                or not now < v["heartbeat"] + PANEL_LEASE
                or not isinstance(v.get("public_url"), str) or not v["public_url"].startswith("https://")
                or not workspace.panel_alive(v["panel_pid"]) or not workspace.panel_alive(v["pid"])):
            return None
    except (TypeError, KeyError):
        return None
    return v


def renew(state, now=None):
    now = _now(now)
    v = active(state, now)
    if v and now - v["heartbeat"] >= RENEW_EVERY:
        v["heartbeat"] = int(now)
        _save(_session_file(state), v)
    return v


def _store(state, now):
    """Auth store bound to the current session; a store from another session is discarded."""
    session = active(state, now)
    if not session:
        return None, None
    store = _read(_auth_file(state))
    if not store or store.get("session") != session["id"]:
        store = {"session": session["id"], "pending": None, "codes": {}, "access": {}, "refresh": {}}
    return session, store


def _commit(state, store):
    _save(_auth_file(state), store)


def _client_live(c, now):
    return c.get("approved") or now < c.get("registered", 0) + CLIENT_TTL


def _redirect_ok(uri):
    return bool(REDIRECT.fullmatch(str(uri)))


def register_client(state, client, now=None):
    now = _now(now)
    _, store = _store(state, now)
    if store is None:
        raise RemoteAuthError("Canal remoto inativo.")
    uris = client.get("redirect_uris") or []
    if not uris or not all(_redirect_ok(u) for u in uris):
        raise RemoteAuthError("redirect_uri nao permitido.")
    clients = {k: c for k, c in _clients(state).items() if _client_live(c, now)}
    loose = sorted((c["registered"], k) for k, c in clients.items() if not c.get("approved"))
    while len(clients) >= MAX_CLIENTS and loose:
        clients.pop(loose.pop(0)[1])
    clients[client["client_id"]] = {**client, "registered": now, "approved": False}
    _save(_clients_file(state), clients)
    log_event(state, "register", str(client.get("client_name") or "")[:60])


def get_client(state, client_id, now=None):
    now = _now(now)
    _, store = _store(state, now)
    c = store is not None and _clients(state).get(client_id)
    if not c or not _client_live(c, now):
        return None
    return {k: v for k, v in c.items() if k not in ("registered", "approved")}


def start_authorization(state, client_id, params, now=None):
    now = _now(now)
    _, store = _store(state, now)
    clients = _clients(state) if store is not None else {}
    if client_id not in clients:
        raise RemoteAuthError("Canal remoto inativo.")
    live = _live_pending(store, None, now)
    # Never swap the request the user may be looking at; a denied one frees the slot at once.
    if live and _decision(state, live["id"]) is not False:
        raise RemoteAuthError("Ja existe um pedido de conexao aguardando no PC.")
    rid = secrets.token_hex(16)
    store["pending"] = {"id": rid, "client_id": client_id, "params": params, "created": now}
    _decision_file(state).unlink(missing_ok=True)
    _commit(state, store)
    log_event(state, "pending", str(clients[client_id].get("client_name") or "")[:60])
    return rid


def _live_pending(store, request_id, now):
    p = store and store.get("pending")
    if not p or (request_id is not None and p["id"] != request_id) or now >= p["created"] + PENDING_TTL:
        return None
    return p


def pending(state, now=None):
    now = _now(now)
    _, store = _store(state, now)
    p = _live_pending(store, None, now)
    if not p or _decision(state, p["id"]) is not None:
        return None
    name = _clients(state).get(p["client_id"], {}).get("client_name") or "cliente desconhecido"
    # client_name is attacker-chosen; the connector id in the ChatGPT callback is what the user can compare.
    match = REDIRECT.fullmatch(str(p["params"].get("redirect_uri", "")))
    connector = match.group(1) if match else "desconhecido"
    return {"id": p["id"], "client_name": str(name)[:60], "connector": connector, "created": p["created"]}


def decide(state, request_id, approve, now=None):
    """Panel side: records the user's click; the server applies it on its next poll."""
    if active(state, now):
        _save(_decision_file(state), {"id": request_id, "approve": bool(approve)})


def _decision(state, request_id):
    d = _read(_decision_file(state))
    if d and d.get("id") == request_id and type(d.get("approve")) is bool:
        return d["approve"]
    return None


def poll_authorization(state, request_id, now=None):
    now = _now(now)
    _, store = _store(state, now)
    p = _live_pending(store, request_id, now)
    if not p:
        return "expired", None
    decision = _decision(state, request_id)
    if decision is None:
        return "waiting", None
    store["pending"] = None
    _decision_file(state).unlink(missing_ok=True)
    name = str(_clients(state).get(p["client_id"], {}).get("client_name") or "")[:60]
    if not decision:
        _commit(state, store)
        log_event(state, "denied", name)
        return "denied", None
    code = secrets.token_urlsafe(32)
    store["codes"][_hash(code)] = {"client_id": p["client_id"], "params": p["params"], "expires_at": now + CODE_TTL}
    _commit(state, store)
    log_event(state, "approved", name)
    return "approved", {"code": code, "params": p["params"]}


def load_code(state, client_id, code, now=None):
    now = _now(now)
    _, store = _store(state, now)
    rec = store and store["codes"].get(_hash(code))
    if not rec or rec["client_id"] != client_id or now >= rec["expires_at"]:
        return None
    return rec


def issue_tokens(state, client_id, code=None, refresh=None, scopes=None, now=None):
    now = _now(now)
    session, store = _store(state, now)
    if store is None:
        raise RemoteAuthError("Canal remoto inativo.")
    if code is not None:
        rec = store["codes"].pop(_hash(code), None)
        if not rec or rec["client_id"] != client_id or now >= rec["expires_at"]:
            raise RemoteAuthError("Codigo invalido.")
        scopes, resource = rec["params"].get("scopes") or [], rec["params"].get("resource")
    elif refresh is not None:
        rec = store["refresh"].pop(_hash(refresh), None)
        if not rec or rec["client_id"] != client_id:
            raise RemoteAuthError("Refresh token invalido.")
        scopes, resource = scopes or rec["scopes"], rec.get("resource")
    else:
        raise RemoteAuthError("Concessao ausente.")
    # One connected client at a time, and only its newest token pair.
    store["access"] = {}
    store["refresh"] = {}
    clients = _clients(state)
    for cid, c in clients.items():
        c["approved"] = cid == client_id
    _save(_clients_file(state), clients)
    expires_in = int(min(ACCESS_TTL, session["deadline"] - now))
    access, refresh_new = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    store["access"][_hash(access)] = {"client_id": client_id, "scopes": scopes,
                                      "expires_at": int(now) + expires_in, "resource": resource}
    store["refresh"][_hash(refresh_new)] = {"client_id": client_id, "scopes": scopes, "resource": resource}
    _commit(state, store)
    return {"access_token": access, "refresh_token": refresh_new, "expires_in": expires_in,
            "scope": " ".join(scopes) or None}


def load_access(state, token, now=None):
    now = _now(now)
    _, store = _store(state, now)
    rec = store and store["access"].get(_hash(token))
    if not rec or now >= rec["expires_at"]:
        return None
    return dict(rec)


def load_refresh(state, client_id, token, now=None):
    _, store = _store(state, _now(now))
    rec = store and store["refresh"].get(_hash(token))
    return dict(rec) if rec and rec["client_id"] == client_id else None


def revoke_token(state, token, now=None):
    _, store = _store(state, _now(now))
    if store is None:
        return
    h = _hash(token)
    if store["access"].pop(h, None) or store["refresh"].pop(h, None):
        _commit(state, store)


def log_event(state, kind, detail=""):
    try:
        path = _file(state, "REMOTE_MCP_LOG.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                  "kind": kind, "detail": detail}, ensure_ascii=True) + "\n")
    except OSError:
        pass
