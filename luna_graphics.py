"""Separately approved, five-minute graphical access to the entire Windows desktop.

Local panel approval is mandatory for every session. Graphics permissions are not
inherited from workspace access and never survive a restart or update. The queue
persists requests, so do not use this channel for secrets.
"""
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime
from pathlib import Path

from luna_history import stopped, update_paused
import luna_workspace as workspace
import luna_wininput as native

TITLE = "LUNA GRAPHICS"
DURATION = 300
PANEL_LEASE = 45
RENEW_EVERY = 10
SESSION = re.compile(r"[0-9a-f]{32}\Z")


class GraphicsError(ValueError):
    pass


def marker(state):
    return Path(state) / "GRAPHICS_SESSION.json"


def revoke(state):
    marker(state).unlink(missing_ok=True)


def supported(cfg):
    return workspace.supported(cfg)


def _save(state, data):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix="graphics-", suffix=".tmp", dir=state)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=True)
        os.replace(temp, marker(state))
    finally:
        Path(temp).unlink(missing_ok=True)


def grant(state, cfg, pid, now=None):
    """Called only by panel after separate, explicit consent for all-screen control."""
    if not supported(cfg) or not native.supported() or stopped(state) or update_paused(state):
        raise GraphicsError("Controle grafico indisponivel ou fila nao autorizada.")
    now = int(time.time() if now is None else now)
    data = {"id": secrets.token_hex(16), "pid": int(pid),
            "panel_pid": os.getpid(), "issued": now,
            "heartbeat": now, "deadline": now + DURATION}
    _save(state, data)
    return data


def active(state, pid, now=None):
    if stopped(state) or update_paused(state):
        return None
    now = time.time() if now is None else now
    try:
        value = json.loads(marker(state).read_text(encoding="utf-8"))
        if (not isinstance(value, dict) or type(value.get("pid")) is not int
                or value["pid"] != pid or type(value.get("panel_pid")) is not int
                or not workspace.panel_alive(value["panel_pid"])
                or not isinstance(value.get("id"), str) or not SESSION.fullmatch(value["id"])
                or type(value.get("issued")) is not int
                or type(value.get("heartbeat")) is not int
                or type(value.get("deadline")) is not int
                or value["deadline"] - value["issued"] != DURATION
                or not value["issued"] <= value["heartbeat"] <= now < value["deadline"]
                or not now < value["heartbeat"] + PANEL_LEASE):
            return None
        return value
    except (OSError, ValueError, KeyError, TypeError):
        return None


def renew(state, pid, now=None):
    now = time.time() if now is None else now
    value = active(state, pid, now)
    if not value:
        return None
    if now - value["heartbeat"] >= RENEW_EVERY:
        value["heartbeat"] = int(now)
        _save(state, value)
    return value


def _text_valid(text):
    return (isinstance(text, str) and 1 <= len(text) <= 80 and
            text.isprintable() and not text.isspace() and
            all(ord(c) <= 0xffff for c in text))


def parse_issue(issue, cfg, repo_id):
    if not supported(cfg) or repo_id != workspace.REPO_ID:
        return None
    if (issue.get("title") != TITLE or issue.get("state") != "open"
            or "pull_request" in issue
            or (issue.get("user") or {}).get("id") != workspace.OWNER_ID
            or (issue.get("user") or {}).get("login", "").casefold() != "helioconde"):
        return None
    body = issue.get("body")
    if not isinstance(body, str) or len(body) > 5000:
        return None
    try:
        req = json.loads(body)
        if not isinstance(req, dict) or type(req.get("v")) is not int or req["v"] != 1:
            return None
        act = req.get("action")
        keys = set(req)
        if act == "graphics_session" and keys == {"v", "action"}:
            return req
        if (act in ("graphics_move", "graphics_click")
                and keys == {"v", "action", "session", "x", "y"}
                and isinstance(req["session"], str) and SESSION.fullmatch(req["session"])
                and type(req["x"]) is int and -32768 <= req["x"] <= 32768
                and type(req["y"]) is int and -32768 <= req["y"] <= 32768):
            return req
        if (act == "graphics_type" and keys == {"v", "action", "session", "text"}
                and isinstance(req["session"], str) and SESSION.fullmatch(req["session"])
                and _text_valid(req["text"])):
            return req
        if (act == "graphics_key" and keys == {"v", "action", "session", "key"}
                and isinstance(req["session"], str) and SESSION.fullmatch(req["session"])
                and isinstance(req["key"], str) and req["key"] in native.KEYS):
            return req
    except (TypeError, ValueError, KeyError):
        pass
    return None


def authorize(state, pid, req, issue=None, now=None):
    now = time.time() if now is None else now
    session = active(state, pid, now)
    if session is None:
        raise GraphicsError("Controle grafico desativado ou expirado.")
    if req["action"] != "graphics_session" and req.get("session") != session["id"]:
        raise GraphicsError("Sessao grafica invalida.")
    if issue is not None:
        try:
            ts = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00")).timestamp()
            if not session["issued"] <= ts <= now or now - ts > 120:
                raise GraphicsError("Pedido grafico antigo ou expirado.")
        except (KeyError, AttributeError, TypeError):
            raise GraphicsError("Horario do pedido invalido.")
    return session


def run(req, state, pid, issue=None):
    session = authorize(state, pid, req, issue)
    if req["action"] == "graphics_session":
        return {"active": True, "scope": "whole_desktop",
                "desktop_bounds": native.bounds(),
                "session": session["id"],
                "expires_in_seconds": max(0, int(session["deadline"] - time.time())),
                "actions": ["graphics_move", "graphics_click", "graphics_type", "graphics_key"]}
    def guard():
        try:
            authorize(state, pid, req, issue)
            return True
        except GraphicsError:
            return False
    return native.execute(req["action"], x=req.get("x"), y=req.get("y"),
                          text=req.get("text"), key=req.get("key"), guard=guard)
