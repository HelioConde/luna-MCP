"""Automatic synthetic PNG transfer diagnostic over the private GitHub queue.

Only a newly generated image is used. This does not transmit screenshots, personal
files, or demonstrate a native ChatGPT attachment / direct MCP connection.
"""
import base64
import hashlib
import json
import os
import secrets
import struct
import tempfile
import time
import zlib
from pathlib import Path

import luna_selftest as selftest
import luna_workspace as workspace
from luna_history import stopped, update_paused

TITLE = "LUNA MEDIA SELFTEST"
INTERVAL = 30 * 60
RETRY = 5 * 60
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_png(token):
    """Encode an original, tiny RGB image without third-party dependencies."""
    seed = bytes.fromhex(token)
    width, height = 8, 8
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # PNG filter: None
        for x in range(width):
            p = (y * width + x) % len(seed)
            raw.extend((seed[p], seed[(p + 3) % len(seed)], seed[(p + 7) % len(seed)]))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (PNG_MAGIC + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def state_file(state):
    return Path(state) / "media-selftest-state.json"


def read_state(state):
    try:
        value = json.loads(state_file(state).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, TypeError, ValueError):
        return {}


def save_state(state, value):
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix="media-selftest-", suffix=".tmp", dir=state)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=True)
        os.replace(temp, state_file(state))
    finally:
        Path(temp).unlink(missing_ok=True)


def check_issue(issue, token):
    if not isinstance(issue, dict) or issue.get("title") != TITLE:
        raise selftest.SelfTestError("Issue de imagem inesperada.")
    if (issue.get("user") or {}).get("id") != workspace.OWNER_ID:
        raise selftest.SelfTestError("Autor inesperado na issue de imagem.")
    try:
        body = json.loads(issue["body"])
    except (KeyError, TypeError, ValueError):
        raise selftest.SelfTestError("Corpo de imagem invalido.")
    if not isinstance(body, dict) or body.get("kind") != "synthetic_png_probe" or body.get("test_id") != token:
        raise selftest.SelfTestError("ID de autoteste de imagem invalido.")
    return body


def perform(gh, state, pid, session_id):
    started = time.monotonic()
    token = secrets.token_hex(16)
    image = make_png(token)
    number = None
    try:
        # Own generated file only. No user-provided path is ever accepted.
        with tempfile.TemporaryDirectory(prefix="luna-synthetic-media-") as directory:
            path = Path(directory) / "probe.png"
            path.write_bytes(image)
            source = path.read_bytes()
            if source != image:
                raise selftest.SelfTestError("Arquivo PNG sintetico alterado no disco.")
            digest = hashlib.sha256(source).hexdigest()
            payload = {"v": 1, "kind": "synthetic_png_probe", "test_id": token,
                       "filename": "probe.png", "size": len(source), "sha256": digest,
                       "data": base64.b64encode(source).decode("ascii")}
            selftest.active_session(state, pid, session_id)
            selftest.verify_queue(gh)
            base = "repos/" + gh.repo
            selftest.active_session(state, pid, session_id)
            created = gh.api(base + "/issues", "POST",
                             {"title": TITLE, "body": json.dumps(payload, ensure_ascii=True)})
            number = created.get("number")
            if type(number) is not int or number <= 0:
                raise selftest.SelfTestError("Numero da issue de imagem invalido.")
            check_issue(created, token)
            selftest.active_session(state, pid, session_id)
            issue = gh.api(base + "/issues/" + str(number))
            body = check_issue(issue, token)
            try:
                returned = base64.b64decode(body["data"], validate=True)
            except (KeyError, ValueError, TypeError):
                raise selftest.SelfTestError("Imagem retornada nao e Base64 valido.")
            if (body.get("filename") != "probe.png" or body.get("size") != len(image)
                    or body.get("sha256") != digest or returned != image
                    or not returned.startswith(PNG_MAGIC)
                    or hashlib.sha256(returned).hexdigest() != digest):
                raise selftest.SelfTestError("Integridade do PNG nao confirmada.")
            reply = ("LUNA MEDIA SELFTEST ACK\n" +
                     json.dumps({"test_id": token, "sha256": digest,
                                 "size": len(returned)}, ensure_ascii=True))
            selftest.active_session(state, pid, session_id)
            sent = gh.api(base + "/issues/" + str(number) + "/comments", "POST", {"body": reply})
            if type(sent.get("id")) is not int:
                raise selftest.SelfTestError("Confirmacao de imagem invalida.")
            selftest.active_session(state, pid, session_id)
            comments = gh.api(base + "/issues/" + str(number) + "/comments?per_page=100")
            if not isinstance(comments, list) or not any(
                    item.get("id") == sent["id"] and item.get("body") == reply
                    and (item.get("user") or {}).get("id") == workspace.OWNER_ID
                    for item in comments):
                raise selftest.SelfTestError("ACK de imagem nao confirmado na fila.")
            selftest.active_session(state, pid, session_id)
            return {"status": "passed", "queue_roundtrip": True, "file_kind": "png",
                    "chatgpt_receipt": "not_verified", "bytes": len(returned),
                    "duration_seconds": round(time.monotonic() - started, 2),
                    "sha256": digest}
    finally:
        if number is not None:
            try:
                selftest.verify_queue(gh)
                gh.api("repos/" + gh.repo + "/issues/" + str(number),
                       "PATCH", {"state": "closed"})
            except (OSError, ValueError, RuntimeError):
                pass


def tick(gh, cfg, state, pid, now=None):
    """Run on authorized sessions only; never upload arbitrary local files."""
    if not workspace.supported(cfg) or stopped(state) or update_paused(state):
        return None
    session = workspace.active(state, pid)
    if not session:
        return None
    now = time.time() if now is None else now
    old = read_state(state)
    if old.get("session") != session["id"]:
        old = {}
    interval = INTERVAL if old.get("status") == "passed" else RETRY
    if now - old.get("last_attempt", 0) < interval:
        return old
    result = {"session": session["id"], "last_attempt": now,
              "status": "running", "queue_roundtrip": False,
              "chatgpt_receipt": "not_verified", "file_kind": "png"}
    save_state(state, result)
    try:
        result.update(perform(gh, state, pid, session["id"]))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        result.update(status="failed", queue_roundtrip=False, error=type(exc).__name__)
    if workspace.active(state, pid) is None:
        result.update(status="revoked", queue_roundtrip=False)
    save_state(state, result)
    return result
