"""Local audit history and emergency stop shared by CLI and dashboard."""
import sqlite3
import os
import json
import tempfile
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def open_history(state):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(state / "queue.sqlite3", timeout=10)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS audit (
            repo TEXT NOT NULL, issue TEXT NOT NULL, number INTEGER NOT NULL,
            action TEXT NOT NULL, stage TEXT NOT NULL, updated TEXT NOT NULL,
            PRIMARY KEY(repo, issue))""")
    return db

def record(db, repo_id, issue_id, number, action, stage):
    # Only protocol metadata; never store prompt, path, response or token.
    with db:
        db.execute("""INSERT INTO audit(repo,issue,number,action,stage,updated)
            VALUES(?,?,?,?,?,?) ON CONFLICT(repo,issue) DO UPDATE SET
            stage=excluded.stage, updated=excluded.updated""",
            (str(repo_id), str(issue_id), int(number), action, stage, utc_now()))

def recent(state, limit=50):
    path = Path(state) / "queue.sqlite3"
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path, timeout=1)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit'").fetchone()
        if not exists:
            return []
        return db.execute("""SELECT updated, number, action, stage FROM audit
            ORDER BY updated DESC, rowid DESC LIMIT ?""",
            (max(1, min(int(limit), 200)),)).fetchall()

def stopped(state):
    return (Path(state) / "STOP").exists()

def set_stop(state):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    (state / "STOP").touch(exist_ok=True)

def clear_stop(state):
    (Path(state) / "STOP").unlink(missing_ok=True)

@contextmanager
def instance_lock(state):
    """OS-managed lock released when process exits, even after a crash."""
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    with (state / "worker.lock").open("a+b") as f:
        if f.seek(0, 2) == 0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Ja existe uma ponte Luna em execucao.") from exc
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)

def write_health(state, stage):
    """Best-effort heartbeat; no credentials, issue payloads or PC identifiers."""
    temp = None
    try:
        state = Path(state)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=state, delete=False) as f:
            temp = Path(f.name)
            json.dump({"pid": os.getpid(), "stage": stage, "updated": utc_now()}, f)
        temp.replace(state / "health.json")
    except OSError:
        pass
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

def read_health(state, pid, max_age=45):
    """Return recent heartbeat status for the specified worker, not proof of liveness."""
    try:
        data = json.loads((Path(state) / "health.json").read_text(encoding="utf-8"))
        if not isinstance(data, dict) or type(data.get("pid")) is not int or data["pid"] <= 0 or data["pid"] != pid:
            return "unknown"
        updated = datetime.fromisoformat(data["updated"])
        if updated.tzinfo is None:
            return "unknown"
        age = (datetime.now(timezone.utc) - updated).total_seconds()
        if not 0 <= age <= max_age:
            return "stale"
        return data["stage"] if data["stage"] in ("connected", "error", "stopped") else "unknown"
    except (OSError, ValueError, KeyError, TypeError):
        return "unknown"

def read_latest_health(state, max_age=45):
    """Read aggregate heartbeat status without exposing PID or requiring a file offer."""
    try:
        data = json.loads((Path(state) / "health.json").read_text(encoding="utf-8"))
        if not isinstance(data, dict) or type(data.get("pid")) is not int:
            return "unknown"
        return read_health(state, data["pid"], max_age)
    except (OSError, ValueError, TypeError):
        return "unknown"

def update_paused(state):
    return (Path(state) / "UPDATE_PAUSE").exists()

def request_update_pause(state):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    (state / "UPDATE_PAUSE").touch(exist_ok=True)

def clear_update_pause(state):
    (Path(state) / "UPDATE_PAUSE").unlink(missing_ok=True)
