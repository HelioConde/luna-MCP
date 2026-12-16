"""Locally approved workspace access while the dashboard is active.

No arbitrary shell, deletion, binary transfer or access to the Luna installation.
Remote requests are explicit file operations; all output stays in the private queue.
"""
import hashlib
import json
import os
import re
import secrets
import stat
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from luna_history import stopped, update_paused

TITLE = "LUNA WORKSPACE"
REPO = "helioconde/luna-control"
REPO_ID = 1499173129
OWNER_ID = 68510529
PANEL_LEASE_SECONDS = 45
PANEL_RENEW_SECONDS = 10
MAX_FILE = 256 * 1024
MAX_WRITE = 3500
MAX_READ = 4000
ROOT = Path(__file__).resolve().parent
TEXT_EXT = {".txt", ".md", ".rst", ".gd", ".gdshader", ".tscn", ".tres", ".godot",
            ".py", ".cs", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json",
            ".toml", ".yaml", ".yml", ".ini", ".cfg", ".xml", ".csv", ".sql", ".java",
            ".c", ".cpp", ".h", ".hpp", ".rs", ".go", ".swift", ".kt", ".lua", ".glsl"}
EXCLUDED = {"node_modules", "venv", "dist", "build", "__pycache__", "luna-mcp", "lunamcp",
            "windows", "program files", "program files (x86)", "programdata"}
DISK_EXCLUDED = {"appdata", "system volume information", "$recycle.bin", "recovery", "boot", "efi",
                 "perflogs", "documents and settings", "msocache", "windows.old", "config.msi",
                 "startup", "start menu", "system32", "syswow64", "sysnative", "system", "drivers",
                 "windowsapps", "wpsystem", "msixvc", "temp", "tmp"}
SHORT_ALIAS = re.compile(r"[^.]*~[0-9]+(?:\..*)?\Z", re.I)
SECRET_WORDS = {"credentials", "credential", "secrets", "secret", "password", "passwords",
                "token", "tokens", "privatekey", "private_key", "auth", "apikey", "api_key"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
SESSION = re.compile(r"[0-9a-f]{32}\Z")
RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?\Z", re.I)

class WorkspaceError(ValueError):
    pass

def supported(cfg):
    return (cfg.get("repository", "").casefold() == REPO
            and cfg.get("allowed_author", "").casefold() == "helioconde"
            and cfg.get("allowed_author_id") == OWNER_ID)

def safe_name(s):
    if not isinstance(s, str) or not 1 <= len(s) <= 180:
        return False
    if s.startswith(".") or s[-1] in ". " or s in (".", "..") or RESERVED.fullmatch(s):
        return False
    if any(ord(c) < 32 or c in '<>:"/\\|?*' for c in s):
        return False
    base = Path(s).stem.casefold()
    words = set(re.split(r"[^a-z0-9]+", base))
    return s.casefold() not in EXCLUDED and not (words & SECRET_WORDS) and base not in SECRET_WORDS

def parts(value):
    if value == "":
        return []
    if not isinstance(value, str) or len(value) > 600:
        raise WorkspaceError("Caminho relativo invalido.")
    p = value.split("/")
    if not all(safe_name(x) for x in p):
        raise WorkspaceError("Caminho ou nome nao permitido.")
    return p

def reject_reparse(path, allow_missing=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if allow_missing:
            return None
        raise WorkspaceError("Caminho inexistente.")
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise WorkspaceError("Links e pontos de reanalise nao permitidos.")
    return info

def is_c_drive_root(path):
    return os.name == "nt" and Path(path) == Path("C:\\")

def validate_root(path, state):
    raw = Path(path)
    if not raw.is_absolute() or (raw == Path(raw.anchor) and not is_c_drive_root(raw)):
        raise WorkspaceError("Escolha uma pasta ou a raiz do disco local C:.")
    for p in (raw, *raw.parents):
        reject_reparse(p)
        if p != Path(p.anchor) and not safe_name(p.name):
            raise WorkspaceError("Pasta protegida ou nao permitida.")
    resolved = raw.resolve(strict=True)
    if not resolved.is_dir():
        raise WorkspaceError("Escolha uma pasta existente.")
    for protected in (ROOT, Path(state).resolve()):
        if resolved == protected or protected in resolved.parents or (resolved in protected.parents and not is_c_drive_root(resolved)):
            raise WorkspaceError("Nao e possivel autorizar a propria Luna ou seus dados.")
    return resolved

def protected_target(root, path, state):
    """Apply checks to both lexical and resolved names, including disk-wide scope."""
    for target in (path, path.resolve(strict=False)):
        if target != root and root not in target.parents:
            raise WorkspaceError("Caminho fora da pasta autorizada.")
        for protected in (ROOT, Path(state).resolve()):
            if target == protected or protected in target.parents:
                raise WorkspaceError("Dados da propria Luna protegidos.")
        if not is_c_drive_root(root):
            continue
        relative = target.relative_to(root)
        if any(not safe_name(x) or x.casefold() in DISK_EXCLUDED or SHORT_ALIAS.fullmatch(x)
               for x in relative.parts):
            raise WorkspaceError("Diretorio de sistema ou nome protegido.")
        if relative.parts and target.exists():
            info = reject_reparse(target)
            if getattr(info, "st_file_attributes", 0) & 0x6:
                raise WorkspaceError("Arquivo ou pasta de sistema/oculta protegida.")
        users = root / "Users"
        if users in target.parents:
            home = Path.home().resolve(strict=False)
            if target != home and home not in target.parents:
                raise WorkspaceError("Perfil de outro usuario protegido.")

def marker(state):
    return Path(state) / "WORKSPACE_SESSION.json"

def revoke(state):
    marker(state).unlink(missing_ok=True)

def create_session(state, path, worker_pid, now=None):
    if stopped(state) or update_paused(state):
        raise WorkspaceError("Ponte parada ou em manutencao.")
    root = validate_root(path, state)
    now = time.time() if now is None else now
    data = {"id": secrets.token_hex(16), "root": str(root), "pid": int(worker_pid),
            "panel_pid": os.getpid(), "issued": int(now), "heartbeat": int(now)}
    save_session(state, data)
    return data

def save_session(state, data):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=state, prefix="workspace-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=True)
        os.replace(temp, marker(state))
    finally:
        Path(temp).unlink(missing_ok=True)

def panel_alive(pid):
    if type(pid) is not int or pid <= 0:
        return False
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            k32.WaitForSingleObject.restype = wintypes.DWORD
            k32.CloseHandle.argtypes = (wintypes.HANDLE,)
            k32.CloseHandle.restype = wintypes.BOOL
            handle = k32.OpenProcess(0x00100000, False, pid)
            if not handle:
                return False
            try:
                return k32.WaitForSingleObject(handle, 0) == 258
            finally:
                k32.CloseHandle(handle)
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, OverflowError):
        return False

def active(state, pid, now=None):
    if stopped(state) or update_paused(state):
        return None
    now = time.time() if now is None else now
    try:
        d = json.loads(marker(state).read_text(encoding="utf-8"))
        if (type(d["pid"]) is not int or d["pid"] != pid
                or not panel_alive(d["panel_pid"])
                or not SESSION.fullmatch(d["id"]) or not isinstance(d["root"], str)
                or type(d["issued"]) is not int or type(d["heartbeat"]) is not int
                or not d["issued"] <= d["heartbeat"] <= now < d["heartbeat"] + PANEL_LEASE_SECONDS):
            return None
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None

def renew(state, pid, now=None):
    """Keep an explicitly approved session alive only while its dashboard runs."""
    now = time.time() if now is None else now
    data = active(state, pid, now)
    if not data:
        return None
    if now - data["heartbeat"] >= PANEL_RENEW_SECONDS:
        data["heartbeat"] = int(now)
        save_session(state, data)
    return data

def parse_issue(issue, cfg, repo_id):
    if not supported(cfg) or repo_id != REPO_ID:
        return None
    if (issue.get("title") != TITLE or issue.get("state") != "open" or "pull_request" in issue
            or (issue.get("user") or {}).get("id") != OWNER_ID
            or (issue.get("user") or {}).get("login", "").casefold() != "helioconde"):
        return None
    raw = issue.get("body")
    if not isinstance(raw, str) or len(raw) > 5000:
        return None
    try:
        d = json.loads(raw)
        if not isinstance(d, dict) or type(d.get("v")) is not int or d["v"] != 1:
            return None
        a = d.get("action")
        k = set(d)
        if a == "workspace_session" and k == {"v", "action"}:
            return d
        if not isinstance(d.get("session"), str) or not SESSION.fullmatch(d["session"]):
            return None
        common = {"v", "action", "session", "path"}
        if a == "workspace_list" and k == common:
            parts(d["path"])
            return d
        if a == "workspace_read" and k == common | {"offset"}:
            if type(d["offset"]) is int and 0 <= d["offset"] <= MAX_FILE and parts(d["path"]):
                return d
        if a == "workspace_write" and k == common | {"expected_sha256", "text"}:
            h = d["expected_sha256"]
            if ((h is None or isinstance(h, str) and HEX.fullmatch(h)) and isinstance(d["text"], str)
                    and len(d["text"].encode("utf-8")) <= MAX_WRITE and parts(d["path"])):
                return d
        if a == "workspace_replace" and k == common | {"expected_sha256", "old", "new"}:
            h = d["expected_sha256"]
            if (isinstance(h, str) and HEX.fullmatch(h) and isinstance(d["old"], str) and d["old"]
                    and isinstance(d["new"], str) and len((d["old"] + d["new"]).encode("utf-8")) <= MAX_WRITE
                    and parts(d["path"])):
                return d
        if a == "workspace_mkdir" and k == common and parts(d["path"]):
            return d
    except (TypeError, ValueError, UnicodeError):
        pass
    return None

def authorize(state, pid, req, issue=None, now=None):
    now = time.time() if now is None else now
    d = active(state, pid, now)
    if not d:
        raise WorkspaceError("Sessao de acesso ampliado desativada ou expirada.")
    if req["action"] != "workspace_session" and req.get("session") != d["id"]:
        raise WorkspaceError("Identificador de sessao diferente.")
    if issue is not None:
        try:
            ts = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00")).timestamp()
            if not d["issued"] <= ts <= now or now - ts > 180:
                raise WorkspaceError("Solicitacao expirada ou anterior a sessao.")
        except (KeyError, TypeError, AttributeError):
            raise WorkspaceError("Data da solicitacao invalida.")
    return d

def locate(root, relative, state, missing=False):
    path = root
    components = parts(relative)
    for i, part in enumerate(components):
        path = path / part
        info = reject_reparse(path, allow_missing=missing and i == len(components) - 1)
        protected_target(root, path, state)
        if info is not None and i != len(components) - 1 and not stat.S_ISDIR(info.st_mode):
            raise WorkspaceError("Pasta intermediaria invalida.")
    protected_target(root, path, state)
    return path

def text_file(path):
    if path.suffix.casefold() not in TEXT_EXT:
        raise WorkspaceError("Somente tipos de texto autorizados.")
    info = reject_reparse(path)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE:
        raise WorkspaceError("Tipo, tamanho ou vinculo de arquivo nao permitido.")
    with path.open("rb") as f:
        raw = f.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE or b"\x00" in raw:
        raise WorkspaceError("Arquivo grande ou binario.")
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        raise WorkspaceError("Arquivo nao esta em UTF-8.")
    return raw, text

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def run(req, state, pid, issue):
    d = authorize(state, pid, req, issue)
    a = req["action"]
    if a == "workspace_session":
        return {"active": True, "session": d["id"], "expires_utc": None, "session_mode": "until_revoked_or_panel_closed",
                "scope": "disk_c" if is_c_drive_root(d["root"]) else "workspace", "actions": ["workspace_list", "workspace_read", "workspace_write", "workspace_replace", "workspace_mkdir"]}
    root = validate_root(d["root"], state)
    path = locate(root, req["path"], state, missing=a in ("workspace_write", "workspace_mkdir"))
    if a == "workspace_list":
        if not path.is_dir():
            raise WorkspaceError("Caminho nao e pasta.")
        entries = []
        for child in sorted(path.iterdir(), key=lambda p: p.name.casefold()):
            if not safe_name(child.name):
                continue
            try:
                info = reject_reparse(child)
                protected_target(root, child, state)
                if stat.S_ISDIR(info.st_mode):
                    entries.append({"name": child.name, "kind": "directory"})
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and child.suffix.casefold() in TEXT_EXT:
                    entries.append({"name": child.name, "kind": "text", "bytes": info.st_size})
            except (WorkspaceError, OSError):
                continue
            if len(entries) > 100:
                break
        authorize(state, pid, req, issue)
        return {"entries": entries[:100], "truncated": len(entries)>100}
    if a == "workspace_read":
        raw, txt = text_file(path)
        offset = req["offset"]
        chunk = txt[offset:offset+MAX_READ]
        authorize(state, pid, req, issue)
        return {"sha256": digest(raw), "text": chunk, "offset": offset,
                "next_offset": offset+len(chunk) if offset+len(chunk)<len(txt) else None}
    if a == "workspace_mkdir":
        authorize(state, pid, req, issue)
        path = locate(root, req["path"], state, missing=True)
        path.mkdir()
        return {"created": True}
    if path.suffix.casefold() not in TEXT_EXT:
        raise WorkspaceError("Somente tipos de texto autorizados.")
    existed = path.exists()
    expected = req["expected_sha256"]
    if existed:
        old_raw, old_text = text_file(path)
        if digest(old_raw) != expected:
            raise WorkspaceError("Arquivo mudou ou hash ausente.")
    elif expected is not None or a != "workspace_write":
        raise WorkspaceError("Arquivo nao existe.")
    if a == "workspace_replace":
        if old_text.count(req["old"]) != 1:
            raise WorkspaceError("Trecho antigo deve ocorrer exatamente uma vez.")
        new_text = old_text.replace(req["old"], req["new"], 1)
    else:
        new_text = req["text"]
    data = new_text.encode("utf-8")
    if len(data)>MAX_FILE or b"\x00" in data:
        raise WorkspaceError("Texto invalido ou grande.")
    authorize(state, pid, req, issue)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".luna-edit-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        authorize(state, pid, req, issue)
        root = validate_root(d["root"], state)
        path = locate(root, req["path"], state, missing=True)
        if existed:
            raw, _ = text_file(path)
            if digest(raw) != expected:
                raise WorkspaceError("Arquivo mudou durante a operacao.")
            os.replace(temporary, path)
        else:
            # Atomic create without replacing an existing target.
            os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {"written": True, "sha256": digest(data), "bytes": len(data)}
