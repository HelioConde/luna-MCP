"""Privacy-limited audit of automatic-update workspace restoration.

This file is diagnostic only. It never contains the approved path, session ID,
worker PID, handoff token or credentials, and it cannot restore permissions.
"""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

VALID = frozenset(("handoff_prepared", "restored", "reauthorization_required", "no_handoff"))
SCHEMA = 1


def marker(state):
    return Path(state) / "UPDATE_WORKSPACE_RESULT.json"


def read(state):
    """Return safe public diagnostic fields only, even if file content is malformed."""
    try:
        data = json.loads(marker(state).read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or type(data.get("v")) is not int
                or data["v"] != SCHEMA or data.get("result") not in VALID
                or not isinstance(data.get("recorded_utc"), str)
                or len(data["recorded_utc"]) > 40):
            return None
        return {"result": data["result"], "recorded_utc": data["recorded_utc"]}
    except (OSError, TypeError, ValueError, KeyError):
        return None


def write(state, result):
    if result not in VALID:
        raise ValueError("Resultado de atualizacao invalido.")
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    data = {"v": SCHEMA, "result": result,
            "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    fd, temp = tempfile.mkstemp(dir=state, prefix="update-access-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out)
        os.replace(temp, marker(state))
    finally:
        Path(temp).unlink(missing_ok=True)
    return read(state)
