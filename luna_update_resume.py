"""One-use authorization handoff for a successful, launcher-managed Luna update.

The expanded workspace permission is NOT persistent across ordinary launches.
The dashboard writes a short-lived ticket only after a verified successful update;
the launcher delivers its nonce to the restarted dashboard. Failed updates, manual
restarts, emergency stops, and expired or replayed tickets never reauthorize.
"""
import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

import luna_workspace as workspace
from luna_history import stopped, update_paused

TTL_SECONDS = 120
TOKEN = re.compile(r"[0-9a-f]{32}\Z")


def marker(state):
    return Path(state) / "WORKSPACE_UPDATE_HANDOFF.json"


def discard(state):
    marker(state).unlink(missing_ok=True)


def read(state):
    try:
        data = json.loads(marker(state).read_text(encoding="utf-8"))
        if (not isinstance(data, dict)
                or type(data.get("v")) is not int or data["v"] != 1
                or not isinstance(data.get("token"), str)
                or not TOKEN.fullmatch(data["token"])
                or not isinstance(data.get("root"), str)
                or type(data.get("issued")) is not int):
            return None
        return data
    except (OSError, TypeError, ValueError):
        return None


def fresh(data, now=None):
    now = time.time() if now is None else now
    return bool(data and 0 <= now - data["issued"] <= TTL_SECONDS)


def prepare(state, root, now=None):
    """Called only after updater returns stage=updated; not during manual restarts."""
    if stopped(state) or update_paused(state):
        raise workspace.WorkspaceError("Parada ou manutencao ativa.")
    # Reapply the full path validations before storing the one-use scope.
    resolved = workspace.validate_root(root, state)
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    data = {"v": 1, "token": secrets.token_hex(16), "root": str(resolved),
            "issued": int(time.time() if now is None else now)}
    fd, name = tempfile.mkstemp(dir=state, prefix="workspace-handoff-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(data, output, ensure_ascii=True)
        os.replace(name, marker(state))
    finally:
        Path(name).unlink(missing_ok=True)
    return data["token"]


def peek_token(state, now=None):
    """Only the supervisor should use this, after exit code 76."""
    data = read(state)
    if not fresh(data, now) or stopped(state) or update_paused(state):
        return None
    return data["token"]


def consume(state, token, now=None):
    """Consume before checking or restoring, so even a failed attempt cannot replay."""
    data = read(state)
    discard(state)
    if (not isinstance(token, str) or not TOKEN.fullmatch(token)
            or not data or data["token"] != token or not fresh(data, now)
            or stopped(state) or update_paused(state)):
        return None
    try:
        return workspace.validate_root(data["root"], state)
    except (OSError, ValueError):
        return None
