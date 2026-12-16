"""Visible panel supervisor; restarts only after a successful update."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def main():
    resume = False
    while True:
        args = [sys.executable, str(ROOT / "luna_dashboard.py")]
        if resume:
            args.append("--resume-bridge")
        code = subprocess.call(args, cwd=str(ROOT), shell=False)
        if code not in (75, 76):
            return code
        resume = code == 76

if __name__ == "__main__":
    raise SystemExit(main())
