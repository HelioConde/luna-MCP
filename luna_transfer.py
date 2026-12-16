"""Single-file, locally confirmed transfer over the private queue."""
import base64
import binascii
import hashlib
import json
import os
import re
import stat
import tempfile
import time
from pathlib import Path
from datetime import datetime

import luna_workspace as workspace
from luna_history import stopped, update_paused

TITLE = "LUNA TRANSFER"
MAX_BYTES = 1024 * 1024
CHUNK_BYTES = 45 * 1024
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt", ".md", ".csv", ".json"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[0-9a-f]{32}\Z")
ROOT = Path(__file__).resolve().parent

class TransferError(ValueError):
    pass

def marker(state):
    return Path(state) / "TRANSFER_OFFER.json"

def atomic_write(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="transfer-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def save(state, data):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    atomic_write(marker(state), json.dumps(data, ensure_ascii=True).encode("utf-8"))

def read_marker(state):
    try:
        d = json.loads(marker(state).read_text(encoding="utf-8"))
        if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not ID.fullmatch(d["id"]):
            return None
        return d
    except (OSError, ValueError, TypeError):
        return None

def side(state, offer, suffix):
    if not ID.fullmatch(offer):
        raise TransferError("Identificador invalido.")
    return Path(state) / ("transfer-" + offer + suffix)

def revoke(state):
    old = read_marker(state)
    marker(state).unlink(missing_ok=True)
    if old:
        for suffix in (".part", ".meta", ".done"):
            side(state, old["id"], suffix).unlink(missing_ok=True)

def valid_path(value, state, receiving=False):
    p = Path(value)
    if not p.is_absolute() or p.suffix.casefold() not in EXTENSIONS:
        raise TransferError("Escolha um arquivo de imagem, PDF ou texto permitido.")
    for item in (p, *p.parents):
        if item == Path(item.anchor):
            continue
        if not workspace.safe_name(item.name):
            raise TransferError("Nome ou caminho protegido.")
        if os.name == "nt" and item.name.casefold() in workspace.DISK_EXCLUDED - {"temp", "tmp"}:
            raise TransferError("Diretorio protegido.")
        workspace.reject_reparse(item, allow_missing=receiving and item == p)
    resolved = p.resolve(strict=False)
    for protected in (ROOT, Path(state).resolve()):
        if resolved == protected or protected in resolved.parents:
            raise TransferError("A propria Luna e seus dados estao protegidos.")
    if receiving:
        if p.exists() or not p.parent.is_dir():
            raise TransferError("Escolha um arquivo novo em pasta existente.")
    else:
        st = workspace.reject_reparse(p)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not 0 < st.st_size <= MAX_BYTES:
            raise TransferError("Arquivo invalido ou acima de 1 MiB.")
    return p

def validate_bytes(path, data):
    if not 0 < len(data) <= MAX_BYTES:
        raise TransferError("Tamanho invalido.")
    ext = path.suffix.casefold()
    if ext == ".png":
        ok = data.startswith(b"\x89PNG\r\n\x1a\n")
    elif ext in (".jpg", ".jpeg"):
        ok = data.startswith(b"\xff\xd8\xff")
    elif ext == ".webp":
        ok = len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    elif ext == ".gif":
        ok = data.startswith((b"GIF87a", b"GIF89a"))
    elif ext == ".pdf":
        ok = data.startswith(b"%PDF-")
    elif ext in EXTENSIONS:
        try:
            data.decode("utf-8")
            ok = b"\x00" not in data
        except UnicodeError:
            ok = False
    else:
        ok = False
    if not ok:
        raise TransferError("Conteudo nao corresponde ao tipo escolhido.")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def read_source(value, state):
    p = valid_path(value, state)
    with p.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    validate_bytes(p, data)
    return data

def prepare(state, mode, path, pid, now=None):
    if mode not in ("send", "receive") or stopped(state) or update_paused(state):
        raise TransferError("Ponte parada ou modo invalido.")
    p = valid_path(path, state, receiving=mode == "receive")
    now = time.time() if now is None else now
    d = {"id": os.urandom(16).hex(), "mode": mode, "path": str(p), "pid": pid,
         "panel_pid": os.getpid(), "issued": int(now), "heartbeat": int(now)}
    if mode == "send":
        data = read_source(p, state)
        d.update(size=len(data), sha256=digest(data))
    revoke(state)
    save(state, d)
    return d

def active(state, pid, now=None):
    if stopped(state) or update_paused(state):
        return None
    now = time.time() if now is None else now
    d = read_marker(state)
    try:
        if (not d or type(d["pid"]) is not int or d["pid"] != pid
                or not workspace.panel_alive(d["panel_pid"]) or not workspace.panel_alive(pid)
                or d["mode"] not in ("send", "receive") or not isinstance(d["path"], str)
                or type(d["issued"]) is not int or type(d["heartbeat"]) is not int
                or not d["issued"] <= d["heartbeat"] <= now < d["heartbeat"] + workspace.PANEL_LEASE_SECONDS):
            return None
        return d
    except (KeyError, TypeError, ValueError, OSError):
        return None

def renew(state, pid, now=None):
    now = time.time() if now is None else now
    d = active(state, pid, now)
    if d and now - d["heartbeat"] >= workspace.PANEL_RENEW_SECONDS:
        d["heartbeat"] = int(now)
        save(state, d)
    return d

def parse_issue(issue, cfg, repo_id):
    user = issue.get("user") or {}
    if (not workspace.supported(cfg) or repo_id != workspace.REPO_ID
            or issue.get("title") != TITLE or issue.get("state") != "open" or "pull_request" in issue
            or user.get("id") != workspace.OWNER_ID or user.get("login", "").casefold() != "helioconde"):
        return None
    body = issue.get("body")
    if not isinstance(body, str) or len(body) > 64000:
        return None
    try:
        d = json.loads(body)
        if not isinstance(d, dict) or type(d.get("v")) is not int or d["v"] != 1:
            return None
        if d.get("action") == "transfer_session" and set(d) == {"v", "action"}:
            return d
        if not isinstance(d.get("offer"), str) or not ID.fullmatch(d["offer"]):
            return None
        if type(d.get("offset")) is not int or not 0 <= d["offset"] < MAX_BYTES:
            return None
        if d.get("action") == "transfer_read" and set(d) == {"v", "action", "offer", "offset"}:
            return d
        if d.get("action") == "transfer_receive" and set(d) == {"v", "action", "offer", "offset", "total", "sha256", "data"}:
            if (type(d["total"]) is int and 0 < d["total"] <= MAX_BYTES
                    and isinstance(d["sha256"], str) and HEX.fullmatch(d["sha256"])
                    and isinstance(d["data"], str) and 0 < len(d["data"]) <= 4*((CHUNK_BYTES+2)//3)):
                chunk = base64.b64decode(d["data"], validate=True)
                if 0 < len(chunk) <= CHUNK_BYTES and d["offset"] + len(chunk) <= d["total"]:
                    return d
    except (ValueError, TypeError, binascii.Error):
        pass
    return None

def authorize(state, pid, req, issue=None):
    d = active(state, pid)
    if not d:
        raise TransferError("Nenhum arquivo autorizado no painel.")
    if req["action"] != "transfer_session" and req.get("offer") != d["id"]:
        raise TransferError("Oferta de arquivo diferente.")
    if issue is not None:
        try:
            created = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
            if created.tzinfo is None or not d["issued"] <= created.timestamp() <= time.time() or time.time()-created.timestamp()>180:
                raise TransferError("Pedido de transferencia expirado.")
        except (KeyError, TypeError, AttributeError):
            raise TransferError("Data invalida.")
    return d

def progress(state, offer):
    part = side(state, offer, ".part")
    done = side(state, offer, ".done")
    if done.is_file():
        return {"complete": True, "received": int(done.read_text(encoding="utf-8"))}
    return {"complete": False, "received": part.stat().st_size if part.is_file() else 0}

def source_bytes(state, pid, offer):
    req = {"action": "transfer_read", "offer": offer}
    d = authorize(state, pid, req)
    if d["mode"] != "send":
        raise TransferError("Oferta nao autoriza leitura.")
    data = read_source(d["path"], state)
    if digest(data) != d["sha256"] or len(data) != d["size"]:
        raise TransferError("Arquivo mudou; autorize novamente.")
    authorize(state, pid, req)
    return data, Path(d["path"]).suffix.casefold()

def run(req, state, pid, issue=None):
    d = authorize(state, pid, req, issue)
    a, offer = req["action"], d["id"]
    if a == "transfer_session":
        result = {"offer": offer, "mode": d["mode"], "name": Path(d["path"]).name,
                  "max_bytes": MAX_BYTES, "chunk_bytes": CHUNK_BYTES}
        if d["mode"] == "send":
            result.update(size=d["size"], sha256=d["sha256"])
        else:
            result.update(progress(state, offer))
        authorize(state, pid, req, issue)
        return result
    if a == "transfer_read":
        data, _ = source_bytes(state, pid, offer)
        offset = req["offset"]
        if not 0 <= offset < len(data):
            raise TransferError("Offset invalido.")
        chunk = data[offset:offset+CHUNK_BYTES]
        authorize(state, pid, req, issue)
        return {"offset": offset, "data": base64.b64encode(chunk).decode("ascii"),
                "next_offset": offset+len(chunk) if offset+len(chunk)<len(data) else None,
                "size": len(data), "sha256": digest(data)}
    if a != "transfer_receive" or d["mode"] != "receive":
        raise TransferError("Oferta nao autoriza recebimento.")
    if progress(state, offer)["complete"]:
        raise TransferError("Arquivo ja recebido; nova autorizacao necessaria.")
    target = valid_path(d["path"], state, receiving=True)
    part, meta = side(state, offer, ".part"), side(state, offer, ".meta")
    expected = {"total": req["total"], "sha256": req["sha256"]}
    if meta.is_file():
        if json.loads(meta.read_text(encoding="utf-8")) != expected:
            raise TransferError("Tamanho ou SHA-256 diferente.")
    elif req["offset"] != 0:
        raise TransferError("Comece pelo offset zero.")
    else:
        atomic_write(meta, json.dumps(expected).encode("utf-8"))
    old = part.read_bytes() if part.is_file() else b""
    if len(old) != req["offset"]:
        raise TransferError("Offset diferente do progresso local.")
    chunk = base64.b64decode(req["data"], validate=True)
    data = old + chunk
    if not chunk or len(chunk)>CHUNK_BYTES or len(data)>min(req["total"],MAX_BYTES):
        raise TransferError("Tamanho invalido.")
    authorize(state, pid, req, issue)
    if len(data) < req["total"]:
        atomic_write(part, data)
        return {"received": len(data), "complete": False}
    if digest(data) != req["sha256"]:
        raise TransferError("SHA-256 do arquivo completo nao confere.")
    validate_bytes(target, data)
    fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".luna-receive-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        authorize(state, pid, req, issue)
        target = valid_path(d["path"], state, receiving=True)
        os.link(temporary, target)
        atomic_write(side(state, offer, ".done"), str(len(data)).encode("utf-8"))
        part.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {"received": len(data), "complete": True, "sha256": digest(data)}
