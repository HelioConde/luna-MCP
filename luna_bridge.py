"""Luna MCP v0.1: private GitHub queue -> explicitly permitted local actions."""
import argparse
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

TITLE = "LUNA"
REPO_PATTERN = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+\Z")
STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "LunaMCP"

def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not REPO_PATTERN.fullmatch(cfg.get("repository", "")):
        raise ValueError("Configure repository owner/name.")
    if cfg["repository"].lower() == "helioconde/luna-mcp":
        raise ValueError("Use um repositorio privado separado do codigo.")
    if not re.fullmatch(r"[A-Za-z0-9-]+", cfg.get("allowed_author", "")):
        raise ValueError("Configure allowed_author.")
    if not isinstance(cfg.get("apps", {}), dict):
        raise ValueError("apps deve ser um objeto.")
    return cfg

def parse_issue(issue, author):
    if ("pull_request" in issue or issue.get("title") != TITLE
        or issue.get("state") != "open"
        or (issue.get("user") or {}).get("login", "").casefold() != author.casefold()):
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
    if action == "status" and set(data) == {"v", "action"}:
        return data
    if action == "open_app" and set(data) == {"v", "action", "app"}:
        if isinstance(data["app"], str) and re.fullmatch(r"[a-z0-9_-]{1,40}", data["app"]):
            return data
    if action == "ask_openclaw" and set(data) == {"v", "action", "prompt"}:
        if isinstance(data["prompt"], str) and 0 < len(data["prompt"].strip()) <= 3000:
            return data
    return None

def claim(db, repo_id, issue_id):
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS claims (repo TEXT, issue TEXT, PRIMARY KEY(repo, issue))")
        cur = db.execute("INSERT OR IGNORE INTO claims VALUES (?, ?)", (str(repo_id), str(issue_id)))
    return cur.rowcount == 1

def status():
    return {"online": True, "system": platform.system(), "version": "0.1.0",
            "openclaw_cli_on_path": bool(shutil.which("openclaw")),
            "approval_required_for_changes": True}

def executable(value):
    p = Path(value)
    if not p.is_absolute() or p.suffix.lower() != ".exe" or not p.is_file():
        raise ValueError("Configure caminho absoluto de um .exe existente.")
    return str(p)

def child_env():
    return {k: v for k, v in os.environ.items()
            if k.upper() not in {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"}}

def approve(question):
    return input(question + " [digite SIM]: ").strip() == "SIM"

def execute(req, cfg):
    action = req["action"]
    if action == "status":
        return json.dumps(status(), ensure_ascii=True)
    if action == "open_app":
        app = req["app"]
        path = cfg.get("apps", {}).get(app)
        if not path:
            return "Aplicativo nao autorizado."
        exe = executable(path)
        if not approve("Abrir " + repr(app) + " (" + repr(exe) + ")?"):
            return "Recusado localmente."
        subprocess.Popen([exe], cwd=str(Path(exe).parent), shell=False,
                         env=child_env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Solicitacao de abertura iniciada."
    if action == "ask_openclaw":
        # Never pass remote text to a Windows command shell.
        oc = cfg.get("openclaw", {})
        if not oc.get("enabled", False):
            return "OpenClaw desabilitado na configuracao local."
        node = executable(oc["node_exe"])
        entry = Path(oc["entrypoint"])
        if not entry.is_absolute() or entry.suffix.lower() not in {".js", ".mjs", ".cjs"} or not entry.is_file():
            raise ValueError("Configure o entrypoint JavaScript local do OpenClaw.")
        agent = oc.get("agent", "main")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", agent):
            raise ValueError("ID de agente invalido.")
        if not approve("Enviar ao OpenClaw (pode executar ferramentas): " + ascii(req["prompt"]) + "?"):
            return "Recusado localmente."
        with tempfile.TemporaryDirectory(prefix="luna-") as folder:
            message = Path(folder) / "task.txt"
            message.write_text(req["prompt"], encoding="utf-8")
            result = subprocess.run(
                [node, str(entry), "agent", "--agent", agent, "--message-file", str(message), "--json"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=180, shell=False, env=child_env())
        if result.returncode != 0:
            print("OpenClaw falhou; diagnostico omitido do GitHub.")
            return "OpenClaw retornou erro; verifique localmente."
        output = result.stdout[:6000]
        print("Resposta (representacao escapada, limitada):\n" + ascii(output))
        if approve("Publicar exatamente esse trecho no repositorio privado?"):
            return "Resposta OpenClaw (trecho JSON escapado): " + ascii(output)
        return "Resposta retida no PC."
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

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(STATE / "config.json"))
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    cfg = load_config(args.config)
    gh = GitHub(cfg["repository"])
    gh.ensure_private()
    STATE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(STATE / "queue.sqlite3", timeout=30)
    print("Luna online. Ctrl+C encerra a ponte. Acoes exigem confirmacao local.")
    try:
        while True:
            try:
                for issue in reversed(gh.issues()):
                    req = parse_issue(issue, cfg["allowed_author"])
                    if req is None:
                        continue
                    gh.ensure_private()
                    if not claim(db, gh.repo_id, issue["id"]):
                        continue
                    try:
                        result = execute(req, cfg)
                    except Exception as exc:
                        print("Falha local:", type(exc).__name__)
                        result = "Falha local: " + type(exc).__name__
                    gh.finish(issue["number"], result)
            except PermissionError:
                raise
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                print("Falha na fila:", type(exc).__name__)
                if args.once:
                    return 1
            if args.once:
                return 0
            time.sleep(20)
    except KeyboardInterrupt:
        print("Luna desconectada.")
    finally:
        db.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
