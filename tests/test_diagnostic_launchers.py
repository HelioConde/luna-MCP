"""Windows launcher regression tests with stub Python scripts, never the real bridge."""
import os
import shutil
import subprocess
import tempfile
import unittest
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Windows batch launchers")
class DiagnosticLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="luna diagnostics ")
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        for name in ("diagnostico.bat", "diagnostico-mcp.bat"):
            shutil.copyfile(ROOT / name, cls.root / name)
        venv.EnvBuilder(with_pip=False).create(cls.root / ".venv")
        (cls.root / "integracoes").mkdir()

    def run_launcher(self, name, root=None):
        return subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", name],
            cwd=root or self.root, input="\n", capture_output=True,
            text=True, timeout=30, check=False,
        )

    def test_combined_diagnostics_run_both_and_preserve_failures(self):
        for local_code, github_code, expected in (
            (0, 0, 0), (7, 0, 7), (0, 9, 9), (7, 9, 7)
        ):
            with self.subTest(local=local_code, github=github_code):
                (self.root / "luna_bridge.py").write_text(
                    "import sys\n"
                    "if sys.argv[1:] == ['--local-doctor']:\n"
                    "    print('LOCAL_FIXTURE')\n"
                    f"    raise SystemExit({local_code})\n"
                    "if sys.argv[1:] == ['--doctor', '--unattended']:\n"
                    "    print('GITHUB_FIXTURE')\n"
                    f"    raise SystemExit({github_code})\n"
                    "raise SystemExit(99)\n",
                    encoding="utf-8",
                )
                result = self.run_launcher("diagnostico.bat")
                self.assertEqual(result.returncode, expected, result.stdout)
                self.assertIn("LOCAL_FIXTURE", result.stdout)
                self.assertIn("GITHUB_FIXTURE", result.stdout)
                self.assertLess(result.stdout.index("LOCAL_FIXTURE"),
                                result.stdout.index("GITHUB_FIXTURE"))
                self.assertIn(f"local={local_code} GitHub={github_code}", result.stdout)

    def test_mcp_launcher_preserves_probe_exit_code(self):
        for code in (0, 7):
            with self.subTest(code=code):
                (self.root / "integracoes" / "luna_mcp_probe.py").write_text(
                    f"print('MCP_FIXTURE')\nraise SystemExit({code})\n",
                    encoding="utf-8",
                )
                result = self.run_launcher("diagnostico-mcp.bat")
                self.assertEqual(result.returncode, code, result.stdout)
                self.assertIn("MCP_FIXTURE", result.stdout)

    def test_mcp_launcher_reports_missing_environment(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copyfile(ROOT / "diagnostico-mcp.bat", Path(root) / "diagnostico-mcp.bat")
            result = self.run_launcher("diagnostico-mcp.bat", root)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Ambiente MCP ausente", result.stdout)


if __name__ == "__main__":
    unittest.main()
