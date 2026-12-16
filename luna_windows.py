"""Explicit, bounded Windows MCP adapter. No arbitrary tool names or remote paths."""
import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ALLOWED_TOOLS = {"window_management", "screenshot_control"}

def validate_desktop(cfg):
    d = cfg.get("windows_mcp", {})
    if not isinstance(d, dict):
        raise ValueError("windows_mcp deve ser objeto.")
    if type(d.get("enabled", False)) is not bool:
        raise ValueError("windows_mcp.enabled deve ser booleano.")
    if d.get("enabled"):
        path = d.get("server_exe")
        digest = d.get("sha256")
        if not isinstance(path, str) or not path or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise ValueError("Configure executavel verificado e SHA256 local do Windows MCP.")
    aliases = d.get("observed_apps", {})
    if not isinstance(aliases, dict) or any(
        not isinstance(k, str) or not re.fullmatch(r"[a-z0-9_-]{1,40}", k)
        or not isinstance(v, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", v)
        for k, v in aliases.items()
    ):
        raise ValueError("observed_apps deve mapear aliases para nomes de processos.")

def verified_server(cfg):
    validate_desktop(cfg)
    d = cfg.get("windows_mcp", {})
    if not d.get("enabled"):
        raise ValueError("Windows MCP desativado na configuracao local.")
    if os.name != "nt":
        raise ValueError("Windows MCP requer Windows.")
    path = Path(d["server_exe"])
    if not path.is_absolute() or path.name.casefold() != "sbroenne.windowsmcp.exe" or not path.is_file():
        raise ValueError("Executavel Windows MCP invalido.")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest.casefold() != d["sha256"].casefold():
        raise ValueError("SHA256 do Windows MCP nao confere.")
    return path

def unpack(result):
    if getattr(result, "isError", False):
        raise RuntimeError("Windows MCP retornou erro.")
    data = getattr(result, "structuredContent", None)
    if not isinstance(data, dict):
        blocks = [b.text for b in result.content if getattr(b, "type", None) == "text"]
        if len(blocks) != 1:
            raise ValueError("Resposta MCP inesperada.")
        data = json.loads(blocks[0])
    if not isinstance(data, dict) or data.get("success") is False:
        raise ValueError("Resposta MCP sem sucesso.")
    return data

async def call(cfg, tool, args):
    # Internal call sites only; remote input never selects a raw tool or arguments.
    if tool not in ALLOWED_TOOLS:
        raise ValueError("Ferramenta nao permitida.")
    exe = verified_server(cfg)
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT","WINDIR","PATH","TEMP","TMP","LOCALAPPDATA","APPDATA","USERPROFILE",
        "SYSTEMDRIVE","PROGRAMFILES","PROGRAMFILES(X86)","PROGRAMDATA","COMSPEC"
    }}
    params = StdioServerParameters(command=str(exe), args=[], env=env)
    async with asyncio.timeout(30):
        with open(os.devnull, "w") as err:
            async with stdio_client(params, errlog=err) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    return unpack(await session.call_tool(tool, arguments=args))

def normalize_process(value):
    if not isinstance(value, str):
        return ""
    return value.casefold().removesuffix(".exe")

def window_summary(data, aliases):
    windows = data.get("windows")
    if not isinstance(windows, list):
        raise ValueError("Formato de lista de janelas desconhecido.")
    if any(not isinstance(w, dict) or not isinstance(w.get("processName"), str) for w in windows):
        raise ValueError("Formato de processo desconhecido.")
    # Never return titles, handles, process IDs, geometry or raw window text.
    return {"apps": {alias: sum(normalize_process(w["processName"]) == normalize_process(process)
                                for w in windows)
                     for alias, process in aliases.items()}}

def inspect_windows(cfg):
    d = cfg.get("windows_mcp", {})
    if not d.get("enabled"):
        return {"error": "Windows MCP desativado."}
    aliases = d.get("observed_apps", {})
    if not aliases:
        return {"apps": {}, "note": "Nenhum aplicativo de observacao cadastrado."}
    try:
        return window_summary(asyncio.run(call(cfg, "window_management", {"action": "list"})), aliases)
    except Exception as exc:
        # Do not expose paths, raw responses or error details to the remote queue.
        return {"error": "Falha de integracao Windows MCP.", "type": type(exc).__name__}

def capture_local(cfg, output):
    # Called only by the local dashboard after explicit consent. No issue action.
    path = Path(output).resolve()
    if path.suffix.casefold() != ".png" or path.exists():
        raise ValueError("Escolha um novo arquivo PNG.")
    data = asyncio.run(call(cfg, "screenshot_control", {
        "action":"capture", "target":"primary_screen", "annotate":False,
        "includeCursor":False, "imageFormat":"png", "outputMode":"file",
        "outputPath":str(path)
    }))
    if data.get("success") is not True or not path.is_file():
        raise RuntimeError("Captura nao confirmada pelo Windows MCP.")
    with path.open("rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Arquivo de captura nao e PNG.")
    return path

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture-local", required=True)
    args = parser.parse_args()
    from luna_bridge import STATE, load_config
    from luna_history import stopped, update_paused, instance_lock
    if stopped(STATE):
        raise SystemExit("Parada de emergencia ativa.")
    try:
        with instance_lock(STATE / "capture"):
            if stopped(STATE) or update_paused(STATE):
                raise RuntimeError("Parada ou manutencao ativa.")
            capture_local(load_config(STATE / "config.json"), args.capture_local)
    except Exception as exc:
        raise SystemExit("Falha na captura: " + type(exc).__name__)
    print("PNG salvo localmente. Nenhuma imagem enviada ao GitHub.")

if __name__ == "__main__":
    main()
