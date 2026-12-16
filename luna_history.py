"""Local audit history and emergency stop shared by CLI and dashboard."""
import sqlite3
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
    with sqlite3.connect(path, timeout=1) as db:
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
