"""Luna MCP v0.15: private GitHub queue -> explicitly permitted local actions."""
import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import time
from pathlib import Path
from luna_windows import validate_desktop, inspect_windows
from luna_review import tick as review_tick
import luna_workspace as workspace
import luna_transfer as transfer
import luna_selftest as selftest
import luna_media_selftest as media_selftest
import luna_update_audit as update_audit
import luna_graphics as graphics
import luna_remote_auth as remote
import luna_wininput as native_input
from luna_history import open_history, record, stopped, instance_lock, write_health, update_paused, read_latest_health
from luna_tools import (valid_alias, validate_permissions, capabilities,
                        fresh_mutation, disk_summary, project_status)

VERSION = "0.15.0"
TITLE = "LUNA"
REPO_PATTERN = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+\Z")
STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LunaMCP"

def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict):
        raise ValueError("Configuracao deve ser um objeto JSON.")
    if not isinstance(cfg.get("repository"), str) or not REPO_PATTERN.fullmatch(cfg["repository"]):
        raise ValueError("Configure repository owner/name.")
    if cfg["repository"].lower() == "helioconde/luna-mcp":
        raise ValueError("Use um repositorio privado separado do codigo.")
    if not isinstance(cfg.get("allowed_author"), str) or not re.fullmatch(r"[A-Za-z0-9-]+", cfg["allowed_author"]):
        raise ValueError("Configure allowed_author.")
    validate_permissions(cfg)
    validate_desktop(cfg)
    return cfg

def parse_issue(issue, author, author_id=None):
    if ("pull_request" in issue or issue.get("title") != TITLE
        or issue.get("state") != "open"
        or (issue.get("user") or {}).get("login", "").casefold() != author.casefold()):
        return None
    if author_id is not None and (issue.get("user") or {}).get("id") != author_id:
        return None
    body = issue.get("body") or ""
    if len(body) > 5000:
        return None
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or type(data.get("v")) is not int or data["v"] != 1:
        return None
    action = data.get("action")
    if action in ("status", "capabilities", "window_status") and set(data) == {"v", "action"}:
        return data
    if action == "project_status" and set(data) == {"v", "action", "project"}:
        if valid_alias(data["project"]):
            return data
    if action == "open_app" and set(data) == {"v", "action", "app"}:
        if isinstance(data["app"], str) and re.fullmatch(r"[a-z0-9_-]{1,40}", data["app"]):
            return data
    return None

def claim(db, repo_id, issue_id):
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS claims (repo TEXT, issue TEXT, PRIMARY KEY(repo, issue))")
        cur = db.execute("INSERT OR IGNORE INTO claims VALUES (?, ?)", (str(repo_id), str(issue_id)))
    return cur.rowcount == 1

def status(state=None):
    """Current authorization and last update result are separate facts."""
    state = STATE if state is None else Path(state)
    current = workspace.active(state, os.getpid())
    result = {"online": True, "system": platform.system(), "version": VERSION,
              **disk_summary(), "expanded_access_active": bool(current),
              "graphics_active": bool(graphics.active(state, os.getpid())),
              "remote_mcp_active": bool(remote.active(state))}
    last = update_audit.read(state)
    if last is not None:
        result["last_update_access"] = last
    return result

def executable(value):
    p = Path(value)
    if not p.is_absolute() or p.suffix.lower() != ".exe" or not p.is_file():
        raise ValueError("Configure caminho absoluto de um .exe existente.")
    return str(p)

def child_env():
    return {k: v for k, v in os.environ.items()
            if k.upper() not in {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"}}

def approve(question):
    try:
        return input(question + " [digite SIM]: ").strip() == "SIM"
    except EOFError:
        return False

def execute(req, cfg, unattended=False, state=None):
    if state is not None and stopped(state):
        return "Parada de emergencia ativa."
    action = req["action"]
    if action == "status":
        return json.dumps(status(state), ensure_ascii=True)
    if action == "capabilities":
        return json.dumps(capabilities(cfg, unattended), ensure_ascii=True)
    if action == "window_status":
        return json.dumps(inspect_windows(cfg), ensure_ascii=True)
    if action == "project_status":
        return json.dumps(project_status(req["project"], cfg), ensure_ascii=True)
    if action == "open_app":
        app = req["app"]
        path = cfg.get("apps", {}).get(app)
        if not path:
            return "Aplicativo nao autorizado."
        exe = executable(path)
        if unattended:
            if app not in cfg.get("unattended_apps", []):
                return "Aplicativo exige confirmacao local; modo remoto recusou."
        elif not approve("Abrir " + repr(app) + " (" + repr(exe) + ")?"):
            return "Recusado localmente."
        if state is not None and stopped(state):
            return "Parada de emergencia ativa."
        subprocess.Popen([exe], cwd=str(Path(exe).parent), shell=False,
                         env=child_env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Solicitacao de abertura iniciada."
    raise ValueError("Acao nao permitida.")

class GitHub:
    def __init__(self, repo):
        self.repo = repo
        self.gh = shutil.which("gh.exe") if os.name == "nt" else shutil.which("gh")
        if not self.gh:
            raise RuntimeError("GitHub CLI nao encontrado.")
        self.repo_id = None
    def api(self, endpoint, method="GET", data=None):
        args = [self.gh, "api", "--hostname", "github.com", "--method", method, endpoint]
        if data is not None:
            args += ["--input", "-"]
        p = subprocess.run(args, input=json.dumps(data) if data is not None else None,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30, check=True, shell=False)
        return json.loads(p.stdout)
    def ensure_private(self):
        repo = self.api("repos/" + self.repo)
        if repo.get("private") is not True or repo.get("visibility") != "private":
            raise PermissionError("Luna exige fila GitHub privada.")
        if self.repo_id is not None and repo["id"] != self.repo_id:
            raise PermissionError("Identidade do repositorio mudou.")
        self.repo_id = repo["id"]
        return self.repo_id
    def issues(self):
        self.ensure_private()
        return self.api("repos/" + self.repo + "/issues?state=open&per_page=100&sort=created&direction=desc")
    def finish(self, number, result):
        self.ensure_private()
        path = "repos/" + self.repo + "/issues/" + str(int(number))
        self.api(path + "/comments", "POST", {"body": "LUNA RESULT\n\n" + result})
        self.ensure_private()
        self.api(path, "PATCH", {"state": "closed"})

def local_diagnostics(state):
    """Offline, read-only checks; never read config contents or contact GitHub."""
    state = Path(state)
    return {"version": VERSION, "python": platform.python_version(),
            "github_cli_available": bool(shutil.which("gh.exe" if os.name == "nt" else "gh")),
            "mcp_sdk_found": importlib.util.find_spec("mcp") is not None,
            "config_present": (state / "config.json").is_file(),
            "stopped": stopped(state), "maintenance": update_paused(state),
            "last_bridge_health": read_latest_health(state)}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(STATE / "config.json"))
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--unattended", action="store_true", help="Somente consultas e apps pre-autorizados; nunca pergunta no terminal.")
    parser.add_argument("--doctor", action="store_true", help="Verifica configuracao e fila sem executar tarefas.")
    parser.add_argument("--local-doctor", action="store_true", help="Diagnostico local sem rede ou execucao de tarefas.")
    args = parser.parse_args()
    if args.local_doctor:
        print(json.dumps(local_diagnostics(STATE), ensure_ascii=True))
        return 0
    cfg = load_config(args.config)
    gh = GitHub(cfg["repository"])
    gh.ensure_private()
    if args.doctor:
        user = gh.api("user")
        if user.get("login", "").casefold() != cfg["allowed_author"].casefold():
            raise PermissionError("Login do GitHub CLI diferente do autor configurado.")
        if cfg.get("allowed_author_id", user.get("id")) != user.get("id"):
            raise PermissionError("ID GitHub diferente do autor configurado.")
        repo = gh.api("repos/" + cfg["repository"])
        if repo.get("has_issues") is not True:
            raise ValueError("Habilite Issues na fila.")
        print("OK: fila privada, Issues habilitadas, identidade conferida.")
        print(json.dumps(capabilities(cfg, args.unattended), ensure_ascii=True))
        return 0
    if stopped(STATE):
        print("Parada ativa. Use o painel para liberar manualmente.")
        return 2
    with instance_lock(STATE):
        if update_paused(STATE):
            print("Manutencao em andamento. Abra o painel para recuperar se necessario.")
            return 3
        return run_loop(gh, cfg, args)

def retry_delay(failures, fast=False):
    """Existing polling cadence; keep diagnostics and actual delay consistent."""
    return min(60, 15 * (2 ** failures)) if failures else (5 if fast else 10)

def run_loop(gh, cfg, args):
    db = open_history(STATE)
    print("Luna online. Ctrl+C encerra a ponte. Modo: " + ("remoto restrito" if args.unattended else "interativo"), flush=True)
    failures = 0
    try:
        while not stopped(STATE) and not update_paused(STATE):
            try:
                issues = gh.issues()
                write_health(STATE, "connected")
                if args.unattended and not args.once:
                    try:
                        review_tick(gh, cfg, issues, STATE, VERSION)
                    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
                        print("Evolucao automatica: falha de consulta", type(exc).__name__, flush=True)
                    try:
                        selftest.tick(gh, cfg, STATE, os.getpid())
                    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
                        print("Autoteste: falha de consulta", type(exc).__name__, flush=True)
                for issue in reversed(issues):
                    if stopped(STATE) or update_paused(STATE):
                        break
                    req = parse_issue(issue, cfg["allowed_author"], cfg.get("allowed_author_id"))
                    private_tool = None
                    if req is None and args.unattended and not args.once:
                        for module in (workspace, transfer, graphics):
                            req = module.parse_issue(issue, cfg, gh.repo_id)
                            if req is not None:
                                private_tool = module
                                break
                    if req is None:
                        continue
                    gh.ensure_private()
                    if stopped(STATE) or update_paused(STATE):
                        break
                    if private_tool is not None:
                        # Do not trust stale list data, edits to an issue, or an account
                        # that differs from the one explicitly authorized in the panel.
                        if gh.api("user").get("id") != workspace.OWNER_ID:
                            continue
                        current_issue = gh.api("repos/" + cfg["repository"] + "/issues/" + str(int(issue["number"])))
                        if (current_issue.get("id") != issue["id"]
                                or private_tool.parse_issue(current_issue, cfg, gh.repo_id) != req):
                            continue
                        issue = current_issue
                    if not claim(db, gh.repo_id, issue["id"]):
                        continue
                    record(db, gh.repo_id, issue["id"], issue["number"], req["action"], "claimed")
                    try:
                        if private_tool is not None:
                            try:
                                result = json.dumps(private_tool.run(req, STATE, os.getpid(), issue), ensure_ascii=True)
                            except (workspace.WorkspaceError, transfer.TransferError,
                                    graphics.GraphicsError, native_input.InputError) as exc:
                                result = json.dumps({"error": str(exc)}, ensure_ascii=True)
                        elif req["action"] == "open_app" and not fresh_mutation(issue):
                            result = "Solicitacao expirada (limite de 15 minutos para acoes)."
                        else:
                            result = execute(req, cfg, args.unattended, STATE)
                    except Exception as exc:
                        print("Falha local:", type(exc).__name__)
                        result = "Falha local: " + type(exc).__name__
                    record(db, gh.repo_id, issue["id"], issue["number"], req["action"], "handled")
                    if stopped(STATE):
                        break
                    if private_tool is not None:
                        # Do not publish file contents after local revocation or expiry.
                        try:
                            private_tool.authorize(STATE, os.getpid(), req, issue)
                        except (workspace.WorkspaceError, transfer.TransferError, graphics.GraphicsError):
                            result = json.dumps({"error": "Sessao revogada, expirada ou nao autorizada; conteudo omitido."})
                    gh.finish(issue["number"], result)
                    record(db, gh.repo_id, issue["id"], issue["number"], req["action"], "reported")
                # Do not delay processing user issues with a non-critical PNG probe.
                if args.unattended and not args.once and not stopped(STATE) and not update_paused(STATE):
                    try:
                        media_selftest.tick(gh, cfg, STATE, os.getpid())
                    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
                        print("Autoteste PNG: falha de consulta", type(exc).__name__, flush=True)
                if failures:
                    print("Fila GitHub: conexao restabelecida.", flush=True)
                failures = 0
            except PermissionError:
                raise
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                failures = min(failures + 1, 3)
                write_health(STATE, "error")
                if args.once:
                    print("Falha na fila:", type(exc).__name__, flush=True)
                    return 1
                print("Falha na fila:", type(exc).__name__,
                      "| Nova consulta em ate", retry_delay(failures), "s", flush=True)
            if args.once:
                return 0
            fast = bool(workspace.active(STATE, os.getpid()) or transfer.active(STATE, os.getpid())
                        or graphics.active(STATE, os.getpid()))
            delay = retry_delay(failures, fast)
            for _ in range(delay):
                if stopped(STATE) or update_paused(STATE):
                    break
                time.sleep(1)
    except KeyboardInterrupt:
        print("Luna desconectada.")
    finally:
        try:
            if workspace.active(STATE, os.getpid()):
                workspace.revoke(STATE)
            if transfer.active(STATE, os.getpid()):
                transfer.revoke(STATE)
            graphics.revoke(STATE)
            remote.revoke(STATE)
        except OSError:
            pass
        write_health(STATE, "stopped")
        db.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
