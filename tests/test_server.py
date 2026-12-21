import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from repo_agent.agent import RepoAgent
from repo_agent.config import Config
from repo_agent.server import Hub, make_handler

from .fakes import FakeClient, text_msg


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(tempfile.mkdtemp())
        cfg = Config(persist=False)
        cls.hub = Hub(
            root, cfg, token="secret",
            factory=lambda sid: RepoAgent(root, cfg, client=FakeClient([text_msg("Salut web")] * 5), session_id=sid),
        )  # fmt: skip
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.hub))
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def post(self, payload, token="secret", raw=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = raw if raw is not None else json.dumps(payload).encode()
        return urllib.request.urlopen(urllib.request.Request(f"{self.base}/api/chat", data, headers))

    def test_index_and_health(self):
        self.assertIn("repo-agent", urllib.request.urlopen(self.base + "/").read().decode())
        health = json.loads(urllib.request.urlopen(self.base + "/api/health").read())
        self.assertTrue(health["ok"])

    def test_chat_streams_sse(self):
        body = self.post({"message": "salut"}).read().decode()
        events = [json.loads(chunk[6:]) for chunk in body.strip().split("\n\n")]
        self.assertEqual("text", events[0]["type"])
        self.assertEqual("Salut web", events[0]["text"])
        self.assertEqual("done", events[-1]["type"])
        self.assertTrue(events[-1]["session_id"])

    def test_auth_required(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post({"message": "x"}, token="mauvais")
        self.assertEqual(401, ctx.exception.code)

    def test_bad_requests(self):
        for kwargs, code in (
            ({"raw": b"{pas du json"}, 400),
            ({"payload": {"message": ""}}, 400),
            ({"payload": {"message": "x", "session_id": "../etc"}}, 400),
            ({"payload": {"message": "x" * 9000}}, 400),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(urllib.error.HTTPError) as ctx:
                self.post(kwargs.get("payload"), **{k: v for k, v in kwargs.items() if k == "raw"})
            self.assertEqual(code, ctx.exception.code)

    def test_run_tests_never_enabled_on_web(self):
        cfg = Config(persist=False, allow_run=True)
        Hub(tempfile.mkdtemp(), cfg)
        self.assertFalse(cfg.allow_run)


if __name__ == "__main__":
    unittest.main()
