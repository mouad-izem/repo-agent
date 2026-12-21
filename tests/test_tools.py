import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from repo_agent.config import Config
from repo_agent.tools import ToolBox, ToolError


def make_project() -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "main.py").write_text("def hello():\n    return 'salut'\n", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "a.txt").write_text("TODO: finir\n", encoding="utf-8")
    (root / ".env").write_text("SECRET=abc TODO\n", encoding="utf-8")
    return root


class FileToolsTest(unittest.TestCase):
    def setUp(self):
        self.root = make_project()
        self.box = ToolBox(self.root, Config(persist=False))

    def test_list_files(self):
        out = self.box.list_files()
        self.assertIn("main.py", out)
        self.assertIn("sub/", out)

    def test_list_files_depth(self):
        self.assertNotIn("sub/a.txt", self.box.list_files(depth=1))
        self.assertIn("sub/a.txt", self.box.list_files(depth=2))

    def test_read_file_numbered_and_range(self):
        self.assertIn("1 | def hello():", self.box.read_file("main.py"))
        self.assertNotIn("def hello", self.box.read_file("main.py", start_line=2))

    def test_search_text_skips_sensitive(self):
        out = self.box.search_text("TODO")
        self.assertIn("sub/a.txt:1", out)
        self.assertNotIn(".env", out)

    def test_search_glob(self):
        self.assertIn("main.py", self.box.search_text("def", glob="*.py"))
        self.assertEqual("Aucun résultat.", self.box.search_text("def", glob="*.md"))

    def test_invalid_regex(self):
        with self.assertRaises(ToolError):
            self.box.search_text("(")

    def test_path_traversal_blocked(self):
        with self.assertRaises(ToolError):
            self.box.read_file("../../etc/passwd")
        with self.assertRaises(ToolError):
            self.box.list_files("..")

    def test_sensitive_file_blocked(self):
        with self.assertRaises(ToolError):
            self.box.read_file(".env")

    def test_binary_file_rejected(self):
        (self.root / "b.bin").write_bytes(b"\xff\xfe\x00\x80")
        with self.assertRaises(ToolError):
            self.box.read_file("b.bin")

    def test_symlink_escape_blocked(self):
        outside = Path(tempfile.mkdtemp()) / "x.txt"
        outside.write_text("secret", encoding="utf-8")
        (self.root / "link.txt").symlink_to(outside)
        with self.assertRaises(ToolError):
            self.box.read_file("link.txt")

    def test_write_report_confined(self):
        self.assertIn("agent_output/r.md", self.box.write_report("r.md", "# ok"))
        self.assertTrue((self.root / "agent_output" / "r.md").is_file())
        for bad in ("../evil.md", "a/b.md", ".hidden", ""):
            with self.assertRaises(ToolError):
                self.box.write_report(bad, "x")

    def test_unknown_tool_and_bad_args(self):
        with self.assertRaises(ToolError):
            self.box.dispatch("rm_rf", {})
        with self.assertRaises(ToolError):
            self.box.dispatch("read_file", {"nope": 1})

    def test_output_clipped(self):
        (self.root / "big.txt").write_text("x\n" * 20000, encoding="utf-8")
        cfg = Config(persist=False, max_tool_output=500)
        out = ToolBox(self.root, cfg).dispatch("read_file", {"path": "big.txt"})
        self.assertLess(len(out), 700)
        self.assertIn("tronquée", out)


class GitToolsTest(unittest.TestCase):
    def setUp(self):
        self.root = make_project()
        try:
            git = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "add", "main.py"], check=True)
            subprocess.run([*git, "commit", "-qm", "init"], check=True)
        except (FileNotFoundError, subprocess.CalledProcessError):
            self.skipTest("git indisponible")
        self.box = ToolBox(self.root, Config(persist=False))

    def test_log_status_diff(self):
        self.assertIn("init", self.box.git_log())
        (self.root / "main.py").write_text("print('changed')\n", encoding="utf-8")
        self.assertIn("main.py", self.box.git_status())
        self.assertIn("+print('changed')", self.box.git_diff())

    def test_ref_injection_blocked(self):
        for bad in ("--output=/tmp/x", "a;rm -rf /", "$(id)"):
            with self.assertRaises(ToolError):
                self.box.git_diff(ref=bad)


class RunTestsToolTest(unittest.TestCase):
    def setUp(self):
        self.root = make_project()
        self.cmd = f"{shlex.quote(sys.executable)} -c \"print('tests ok')\""

    def test_hidden_when_disabled(self):
        box = ToolBox(self.root, Config(persist=False))
        self.assertNotIn("run_tests", [s["name"] for s in box.schemas])
        with self.assertRaises(ToolError):
            box.dispatch("run_tests", {})

    def test_requires_confirmation(self):
        cfg = Config(persist=False, allow_run=True, test_command=self.cmd)
        with self.assertRaises(ToolError):
            ToolBox(self.root, cfg, confirm=lambda _c: False).dispatch("run_tests", {})
        with self.assertRaises(ToolError):
            ToolBox(self.root, cfg, confirm=None).dispatch("run_tests", {})

    def test_runs_when_confirmed(self):
        cfg = Config(persist=False, allow_run=True, test_command=self.cmd)
        out = ToolBox(self.root, cfg, confirm=lambda _c: True).dispatch("run_tests", {})
        self.assertIn("Code de sortie : 0", out)
        self.assertIn("tests ok", out)


if __name__ == "__main__":
    unittest.main()
