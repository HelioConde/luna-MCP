"""Opt-in updater for Luna's own trusted GitHub repository."""
import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from luna_history import instance_lock, stopped

ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LunaMCP"
ORIGIN = "https://github.com/HelioConde/luna-MCP.git"
API = "repos/HelioConde/luna-MCP/actions/workflows/tests.yml/runs"
SHA = re.compile(r"[0-9a-f]{40}\Z")

class UpdateBlocked(Exception):
    pass

def command(exe, args, root, timeout=45):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GH_PROMPT_DISABLED"] = "1"
    p = subprocess.run([exe, *args], cwd=str(root), env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, shell=False,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode != 0:
        raise UpdateBlocked("Comando Git/GitHub falhou; nada sera forcado.")
    return p.stdout.strip()

def git(root, *args):
    exe = shutil.which("git.exe" if os.name == "nt" else "git")
    if not exe:
        raise UpdateBlocked("Git nao instalado.")
    return command(exe, ["-c", "core.fsmonitor=false", "-c", "protocol.file.allow=never",
                         "-c", "protocol.ext.allow=never", *args], root)

def sha(value):
    if not SHA.fullmatch(value):
        raise UpdateBlocked("Identificador de commit invalido.")
    return value

def local_head(root):
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != Path(root).resolve():
        raise UpdateBlocked("Pasta nao e a raiz da Luna.")
    remote = git(root, "remote", "get-url", "--all", "origin")
    if remote.casefold() != ORIGIN.casefold():
        raise UpdateBlocked("Origin diferente do repositorio oficial Luna.")
    if git(root, "symbolic-ref", "--short", "HEAD") != "main":
        raise UpdateBlocked("Atualizacao somente na branch main.")
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer", "BISECT_LOG"):
        p = Path(git(root, "rev-parse", "--git-path", marker))
        if not p.is_absolute():
            p = Path(root) / p
        if p.exists():
            raise UpdateBlocked("Operacao Git em andamento.")
    if git(root, "status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"):
        raise UpdateBlocked("Alteracoes locais detectadas. Atualizacao bloqueada.")
    return sha(git(root, "rev-parse", "HEAD"))

def remote_head(root):
    rows = git(root, "ls-remote", "--exit-code", ORIGIN, "refs/heads/main").splitlines()
    if len(rows) != 1:
        raise UpdateBlocked("Referencia main remota inesperada.")
    parts = rows[0].split()
    if len(parts) != 2 or parts[1] != "refs/heads/main":
        raise UpdateBlocked("Referencia main invalida.")
    return sha(parts[0])

def ci_passed(root, target):
    gh = shutil.which("gh.exe" if os.name == "nt" else "gh")
    if not gh:
        raise UpdateBlocked("GitHub CLI necessario para verificar testes.")
    query = API + "?head_sha=" + sha(target) + "&branch=main&event=push&status=success&per_page=10"
    data = json.loads(command(gh, ["api", "--hostname", "github.com", query], root))
    return any(r.get("head_sha") == target and r.get("head_branch") == "main"
               and r.get("event") == "push" and r.get("status") == "completed"
               and r.get("conclusion") == "success" for r in data.get("workflow_runs", []))

def check(root):
    current = local_head(root)
    target = remote_head(root)
    if current == target:
        return {"stage":"current", "current":current}
    if not ci_passed(root, target):
        return {"stage":"waiting_ci", "current":current, "target":target}
    return {"stage":"available", "current":current, "target":target}

def apply(root, state, expected):
    expected = sha(expected)
    # Shares the worker's OS lock: never pull with a live queue worker.
    with instance_lock(state), instance_lock(Path(state) / "capture"):
        if not enabled(state):
            raise UpdateBlocked("Atualizacao automatica desativada.")
        if stopped(state):
            raise UpdateBlocked("Parada de emergencia ativa.")
        found = check(root)
        if found["stage"] == "current":
            return found
        if found["stage"] != "available" or found.get("target") != expected:
            raise UpdateBlocked("Versao mudou ou testes ainda nao aprovados.")
        git(root, "fetch", "--no-tags", "--no-recurse-submodules", ORIGIN, "refs/heads/main")
        fetched = sha(git(root, "rev-parse", "FETCH_HEAD"))
        if fetched != expected:
            raise UpdateBlocked("Main mudou durante a verificacao.")
        before = local_head(root)
        if before != found["current"] or stopped(state) or not enabled(state):
            raise UpdateBlocked("Estado local mudou durante a atualizacao.")
        git(root, "merge-base", "--is-ancestor", before, fetched)
        # Exact reviewed commit, fast-forward only. Equivalent to fetch + pull
        # without an unchecked second fetch, rebase, reset or stash.
        hooks = Path(state) / "disabled-update-hooks"
        hooks.mkdir(parents=True, exist_ok=True)
        git(root, "-c", "core.hooksPath=" + str(hooks), "merge", "--ff-only", "--no-edit", fetched)
        after = sha(git(root, "rev-parse", "HEAD"))
        if after != fetched:
            raise UpdateBlocked("HEAD inesperado apos atualizacao.")
        return {"stage":"updated", "previous":before, "current":after}

def enabled(state=STATE):
    return (Path(state) / "AUTO_UPDATE").is_file()

def enable(state=STATE):
    Path(state).mkdir(parents=True, exist_ok=True)
    (Path(state) / "AUTO_UPDATE").touch(exist_ok=True)

def disable(state=STATE):
    (Path(state) / "AUTO_UPDATE").unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", metavar="SHA")
    args = parser.parse_args()
    try:
        if args.apply and not enabled():
            raise UpdateBlocked("Atualizacao automatica nao autorizada localmente.")
        result = apply(ROOT, STATE, args.apply) if args.apply else check(ROOT)
    except (UpdateBlocked, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        result = {"stage":"blocked", "reason": str(exc) if isinstance(exc, UpdateBlocked) else type(exc).__name__}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result["stage"] != "blocked" else 1

if __name__ == "__main__":
    raise SystemExit(main())
