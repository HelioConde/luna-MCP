"""Visible panel supervisor; restarts only after a successful update."""
import subprocess
import sys
from pathlib import Path
import luna_update_resume as update_resume
from luna_bridge import STATE

ROOT = Path(__file__).resolve().parent

def main():
    resume = False
    workspace_token = None
    while True:
        args = [sys.executable, str(ROOT / "luna_dashboard.py")]
        if resume:
            args.append("--resume-bridge")
            if workspace_token:
                args.extend(["--resume-workspace", workspace_token])
        code = subprocess.call(args, cwd=str(ROOT), shell=False)
        if code not in (75, 76):
            update_resume.discard(STATE)
            return code
        resume = code == 76
        workspace_token = update_resume.peek_token(STATE) if resume else None
        if not resume:
            update_resume.discard(STATE)

if __name__ == "__main__":
    raise SystemExit(main())
