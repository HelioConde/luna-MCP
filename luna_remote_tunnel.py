"""Tailscale Funnel on/off for the optional remote MCP channel (v0.15)."""
import json
import os
import subprocess
from pathlib import Path

TAILSCALE = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"


class TunnelError(RuntimeError):
    pass


def _installed():
    return TAILSCALE.is_file()


def _run(*args):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run([str(TAILSCALE), *args], capture_output=True, text=True,
                          timeout=20, creationflags=flags)


def public_url():
    if not _installed():
        raise TunnelError("Tailscale nao instalado ou nao conectado.")
    try:
        status = json.loads(_run("status", "--json").stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        status = {}
    name = ((status.get("Self") or {}).get("DNSName") or "").rstrip(".")
    if status.get("BackendState") != "Running" or not name:
        raise TunnelError("Tailscale nao instalado ou nao conectado.")
    return "https://" + name


def _proxies():
    """Proxy targets of the current serve/funnel config; None if unreadable."""
    try:
        cfg = json.loads(_run("funnel", "status", "--json").stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return [h.get("Proxy") for site in (cfg.get("Web") or {}).values()
            for h in (site.get("Handlers") or {}).values()]


def _ours(proxies, port):
    return proxies is not None and all(p == f"http://127.0.0.1:{port}" for p in proxies)


def enable(port):
    if not _installed():
        raise TunnelError("Tailscale nao instalado ou nao conectado.")
    if not _ours(_proxies(), port):
        raise TunnelError("O Funnel/Serve do Tailscale ja esta em uso por outra configuracao.")
    try:
        done = _run("funnel", "--bg", str(port))
    except (OSError, subprocess.SubprocessError) as exc:
        raise TunnelError("Falha ao ligar o Funnel.") from exc
    if done.returncode != 0:
        raise TunnelError("Falha ao ligar o Funnel: " + (done.stderr or done.stdout).strip()[:200])


def disable(port=8765):
    """Best effort; only removes a config that points at the Luna port."""
    try:
        if _installed():
            proxies = _proxies()
            if proxies and _ours(proxies, port):
                _run("funnel", "--https=443", "off")
    except (OSError, subprocess.SubprocessError):
        pass
