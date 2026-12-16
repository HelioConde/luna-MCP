"""Bounded local read-only tools used by Luna. No remote paths or shell input."""
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ALIAS = re.compile(r"[a-z0-9_-]{1,40}\Z")

def valid_alias(value):
    return isinstance(value, str) and bool(ALIAS.fullmatch(value))

def validate_permissions(cfg):
    apps = cfg.get("apps", {})
    projects = cfg.get("projects", {})
    unattended = cfg.get("unattended_apps", [])
    for mapping in (apps, projects):
        if not isinstance(mapping, dict) or any(
            not valid_alias(k) or not isinstance(v, str) or not v
            for k, v in mapping.items()
        ):
            raise ValueError("Apps e projects devem mapear aliases para caminhos locais.")
    if not isinstance(unattended, list) or any(
        not valid_alias(x) or x not in apps for x in unattended
    ):
        raise ValueError("unattended_apps deve listar somente aplicativos cadastrados.")
    if "allowed_author_id" in cfg and (
        type(cfg["allowed_author_id"]) is not int or cfg["allowed_author_id"] <= 0
    ):
        raise ValueError("allowed_author_id deve ser um ID GitHub positivo.")

def capabilities(cfg, unattended=False):
    return {
        "actions": ["status", "capabilities", "project_status", "open_app", "window_status"],
        "apps": sorted(cfg.get("apps", {})),
        "projects": sorted(cfg.get("projects", {})),
        "windows_mcp_enabled": cfg.get("windows_mcp", {}).get("enabled", False),
        "observed_apps": sorted(cfg.get("windows_mcp", {}).get("observed_apps", {})),
        "unattended": unattended,
        "unattended_apps": sorted(cfg.get("unattended_apps", [])) if unattended else [],
    }

def fresh_mutation(issue, now=None, max_age=900):
    try:
        created = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
        if created.tzinfo is None:
            return False
        age = ((now or datetime.now(timezone.utc)) - created).total_seconds()
        return 0 <= age <= max_age
    except (AttributeError, KeyError, TypeError, ValueError):
        return False

def disk_summary():
    root = Path(os.environ.get("SystemDrive", "C:") + "\\") if os.name == "nt" else Path("/")
    usage = shutil.disk_usage(root)
    return {"disk_free_percent": round(usage.free * 100 / usage.total, 1)}

def project_status(alias, cfg):
    path = cfg.get("projects", {}).get(alias)
    if not path:
        return {"error": "Projeto nao cadastrado."}
    project = Path(path)
    if not project.is_absolute() or not project.is_dir():
        return {"error": "Pasta de projeto indisponivel."}
    git = shutil.which("git.exe" if os.name == "nt" else "git")
    if not git:
        return {"error": "Git nao encontrado."}
    # Explicitly disable fsmonitor and optional index writes. Never publish
    # filenames, local paths, branch names, commit messages or raw stderr.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_TERMINAL_PROMPT"] = "0"
    p = subprocess.run(
        [git, "--no-optional-locks", "-c", "core.fsmonitor=false",
         "-c", "core.untrackedCache=false", "-C", str(project),
         "status", "--porcelain=v1", "-z", "--no-renames",
         "--untracked-files=no", "--ignore-submodules=all"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL, timeout=15, shell=False, env=env)
    if p.returncode != 0:
        return {"error": "Projeto Git indisponivel."}
    entries = [item for item in p.stdout.split(b"\x00") if item]
    return {"project": alias, "tracked_changes": len(entries),
            "tracked_clean": not entries, "untracked_checked": False,
            "submodules_checked": False}
