import json
import tempfile
import unittest
from pathlib import Path

from repo_agent.agent import RepoAgent
from repo_agent.config import Config

from .fakes import FakeClient, text_msg, tool_msg


def project() -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return root


class AgentLoopTest(unittest.TestCase):
    def setUp(self):
        self.root = project()
        self.cfg = Config(persist=False, max_steps=5)

    def test_direct_answer(self):
        client = FakeClient([text_msg("Bonjour")])
        chunks = []
        agent = RepoAgent(self.root, self.cfg, client=client, on_text=chunks.append)
        self.assertEqual("Bonjour", agent.ask("salut"))
        self.assertEqual(["Bonjour"], chunks)
        self.assertEqual(1, agent.usage.api_calls)

    def test_tool_round_trip(self):
        client = FakeClient([tool_msg("read_file", {"path": "app.py"}), text_msg("Il affiche hi.")])
        events = []
        agent = RepoAgent(self.root, self.cfg, client=client, on_event=events.append)
        self.assertEqual("Il affiche hi.", agent.ask("que fait app.py ?"))
        self.assertEqual("read_file", events[0]["name"])
        result = agent.messages[2]["content"][0]
        self.assertEqual("tool_result", result["type"])
        self.assertFalse(result["is_error"])
        self.assertIn("print('hi')", result["content"])
        self.assertEqual(1, agent.usage.tool_calls)
        json.dumps(agent.messages)  # l'historique doit être sérialisable

    def test_tool_error_is_reported_not_raised(self):
        client = FakeClient([tool_msg("read_file", {"path": "../../etc/passwd"}), text_msg("Refusé.")])
        agent = RepoAgent(self.root, self.cfg, client=client)
        agent.ask("lis passwd")
        self.assertTrue(agent.messages[2]["content"][0]["is_error"])

    def test_unknown_tool_is_error(self):
        client = FakeClient([tool_msg("rm_rf", {}), text_msg("ok")])
        agent = RepoAgent(self.root, self.cfg, client=client)
        agent.ask("x")
        self.assertTrue(agent.messages[2]["content"][0]["is_error"])

    def test_max_steps(self):
        script = [tool_msg("list_files", {}, tool_id=f"t{i}") for i in range(5)]
        agent = RepoAgent(self.root, self.cfg, client=FakeClient(script))
        self.assertIn("Limite d'étapes", agent.ask("boucle"))

    def test_history_rolled_back_on_error(self):
        client = FakeClient([tool_msg("list_files", {}), RuntimeError("API down")])
        agent = RepoAgent(self.root, self.cfg, client=client)
        with self.assertRaises(RuntimeError):
            agent.ask("x")
        self.assertEqual([], agent.messages)

    def test_max_tokens_notice(self):
        agent = RepoAgent(self.root, self.cfg, client=FakeClient([text_msg("début", "max_tokens")]))
        self.assertIn("tronquée", agent.ask("x"))

    def test_run_tests_not_offered_by_default(self):
        client = FakeClient([text_msg("ok")])
        RepoAgent(self.root, self.cfg, client=client).ask("x")
        names = [t["name"] for t in client.messages.calls[0]["tools"]]
        self.assertNotIn("run_tests", names)
        self.assertIn("read_file", names)


class SessionPersistenceTest(unittest.TestCase):
    def test_session_resumes(self):
        root = project()
        cfg = Config(persist=True, sessions_dir=Path(tempfile.mkdtemp()))
        first = RepoAgent(root, cfg, client=FakeClient([text_msg("A")]), session_id="demo")
        first.ask("première question")
        second_client = FakeClient([text_msg("B")])
        second = RepoAgent(root, cfg, client=second_client, session_id="demo")
        self.assertEqual(2, len(second.messages))
        second.ask("suite")
        self.assertEqual(4, len(second_client.messages.calls[0]["messages"]) + 1)

    def test_invalid_session_id(self):
        with self.assertRaises(ValueError):
            RepoAgent(project(), Config(persist=False), client=FakeClient([]), session_id="../x")


if __name__ == "__main__":
    unittest.main()
