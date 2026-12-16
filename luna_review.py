"""Opt-in, leased requests for reviewed improvements to Luna itself.

Only publishes bounded diagnostics to the owner's private control queue.
The cloud task proposes code via PRs; this module never executes suggestions.
"""
import json
import re
import time
import uuid
import os
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from luna_history import stopped, update_paused
from luna_tools import disk_summary
from luna_update import enabled as updates_enabled

TITLE = "LUNA REVIEW"
REPO = "helioconde/luna-control"
REPO_ID = 1499173129
OWNER_ID = 68510529
INTERVAL = 86400
RENEW = 120
LEASE = 300

def supported(cfg):
    return (cfg.get("repository", "").casefold() == REPO
            and cfg.get("allowed_author", "").casefold() == "helioconde"
            and cfg.get("allowed_author_id", OWNER_ID) == OWNER_ID)

def enabled(state):
    return (Path(state) / "AUTO_REVIEW").is_file()

def enable(state):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    (state / "AUTO_REVIEW").touch(exist_ok=True)

def disable(state):
    (Path(state) / "AUTO_REVIEW").unlink(missing_ok=True)

def active(state):
    return enabled(state) and updates_enabled(state) and not stopped(state) and not update_paused(state)

def read_state(state):
    try:
        data = json.loads((Path(state) / "review-state.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def save_state(state, data):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=state, prefix="review-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=True)
        os.replace(name, state / "review-state.json")
    finally:
        Path(name).unlink(missing_ok=True)

def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")

def payload(cfg, token, now, version):
    return {"v": 1, "kind": "improvement_review", "request_id": token,
            "lease_until": iso(now + LEASE), "version": version,
            "health": {**disk_summary(), "registered_projects": len(cfg.get("projects", {})),
                       "registered_apps": len(cfg.get("apps", {})),
                       "preapproved_apps": len(cfg.get("unattended_apps", [])),
                       "windows_mcp_enabled": bool(cfg.get("windows_mcp", {}).get("enabled")),
                       "auto_update": True}}

def owns(issue, token):
    if not token or not re.fullmatch("[0-9a-f]{32}", token):
        return False
    try:
        doc = json.loads(issue.get("body") or "")
        return (issue.get("title") == TITLE and "pull_request" not in issue
                and issue["user"]["id"] == OWNER_ID
                and doc.get("kind") == "improvement_review"
                and doc.get("request_id") == token)
    except (KeyError, AttributeError, ValueError, TypeError):
        return False

def verify(gh):
    if gh.ensure_private() != REPO_ID:
        raise PermissionError("Fila de evolucao diferente da autorizada.")
    if gh.api("user").get("id") != OWNER_ID:
        raise PermissionError("Identidade de evolucao diferente da autorizada.")

def tick(gh, cfg, issues, state, version, now=None):
    """One tick under the bridge instance lock. No new requests while disabled.
    A five-minute lease must remain fresh for cloud writes/merge.
    """
    if not supported(cfg):
        return
    now = time.time() if now is None else now
    data = read_state(state)
    token = data.get("request_id")
    number = data.get("number")
    allowed = active(state)
    if token and not number:
        # Recover after a request was accepted but the network response was lost.
        for item in issues:
            if owns(item, token):
                number = item["number"]
                data["number"] = number
                save_state(state, data)
                break
    if token and number:
        if allowed and now - data.get("last_renew", 0) < RENEW:
            return
        if not allowed and now - data.get("last_cancel", 0) < RENEW:
            return
        verify(gh)
        path = "repos/" + cfg["repository"] + "/issues/" + str(int(number))
        item = gh.api(path)
        if not owns(item, token) or item.get("state") != "open":
            data.update(request_id=None, number=None, status="Pedido encerrado")
            save_state(state, data)
            return
        if not active(state):
            # Recheck consent after network read. No renewal while disabled.
            data["last_cancel"] = now
            save_state(state, data)
            gh.ensure_private()
            gh.api(path, "PATCH", {"state": "closed", "state_reason": "not_planned"})
            data.update(request_id=None, number=None, status="Pedido cancelado")
            save_state(state, data)
            return
        data["last_renew"] = now
        save_state(state, data)
        body = json.dumps(payload(cfg, token, now, version), ensure_ascii=True)
        gh.ensure_private()
        if not active(state):
            return
        gh.api(path, "PATCH", {"body": body})
        data["status"] = "Pedido ativo #" + str(number)
        save_state(state, data)
        return
    if not allowed or now - data.get("last_attempt", 0) < INTERVAL:
        return
    verify(gh)
    if not active(state):
        return
    token = uuid.uuid4().hex
    body = json.dumps(payload(cfg, token, now, version), ensure_ascii=True)
    # Reserve the daily attempt before POST: avoid duplicate requests on timeout.
    data = {"request_id": token, "number": None, "last_attempt": now,
            "last_renew": now, "status": "Enviando pedido"}
    save_state(state, data)
    gh.ensure_private()
    if not active(state):
        return
    item = gh.api("repos/" + cfg["repository"] + "/issues", "POST", {"title": TITLE, "body": body})
    if not owns(item, token) or item.get("state") != "open":
        raise ValueError("Resposta inesperada ao criar pedido.")
    data.update(number=item["number"], status="Pedido ativo #" + str(item["number"]))
    save_state(state, data)
