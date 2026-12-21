import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from repo_agent import cli

from .fakes import FakeClient, text_msg, tool_msg


def run_cli(argv, script=None):
    out, err = io.StringIO(), io.StringIO()
    home = tempfile.mkdtemp()
    env = {"ANTHROPIC_API_KEY": "test", "REPO_AGENT_HOME": home}
    with mock.patch.dict(os.environ, env), mock.patch(
        "repo_agent.agent._make_client", lambda: FakeClient(script or [])
    ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        (Path(self.root) / "app.py").write_text("print('hi')\n", encoding="utf-8")

    def test_ask_streams_answer(self):
        code, out, _ = run_cli(["ask", "salut", "--path", self.root, "--no-save"], [text_msg("Réponse")])
        self.assertEqual(0, code)
        self.assertIn("Réponse", out)

    def test_ask_verbose_shows_tools(self):
        script = [tool_msg("list_files", {}), text_msg("fini")]
        code, _, err = run_cli(["ask", "x", "--path", self.root, "--no-save", "-v"], script)
        self.assertEqual(0, code)
        self.assertIn("list_files", err)

    def test_report_writes_file(self):
        script = [tool_msg("write_report", {"filename": "rapport.md", "content": "# Audit"}), text_msg("ok")]
        code, _, _ = run_cli(["report", "--path", self.root, "--no-save"], script)
        self.assertEqual(0, code)
        self.assertEqual("# Audit", (Path(self.root) / "agent_output" / "rapport.md").read_text())

    def test_missing_api_key(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), contextlib.redirect_stderr(err):
            code = cli.main(["ask", "x", "--path", self.root])
        self.assertEqual(2, code)

    def test_sessions_command(self):
        code, _, _ = run_cli(["sessions"])
        self.assertEqual(0, code)

    def test_serve_refuses_public_host_without_token(self):
        code, _, err = run_cli(["serve", "--path", self.root, "--host", "0.0.0.0"])
        self.assertEqual(2, code)
        self.assertIn("jeton", err)


if __name__ == "__main__":
    unittest.main()
