"""Serveur web minimal (bibliothèque standard uniquement) : API en streaming SSE + interface.

Sécurité : écoute sur 127.0.0.1 par défaut ; refuse un hôte non local sans jeton ;
jeton comparé en temps constant ; pas d'exécution de tests via le serveur.
"""

from __future__ import annotations

import hmac
import json
import sys
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from .agent import RepoAgent
from .config import Config
from .memory import valid_session_id
from .web_ui import INDEX_HTML

MAX_BODY = 64 * 1024
MAX_MESSAGE = 8000
MAX_SESSIONS = 50
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class Hub:
    """Garde les agents actifs en mémoire (un par session) avec un verrou chacun."""

    def __init__(self, root: str | Path, config: Config, token: str | None = None,
                 factory: Callable[[str], RepoAgent] | None = None):  # fmt: skip
        self.root, self.token = Path(root), token
        self.config = config
        self.config.allow_run = False  # jamais d'exécution de commandes depuis le web
        self._factory = factory or (lambda sid: RepoAgent(self.root, self.config, session_id=sid))
        self._sessions: OrderedDict[str, tuple[RepoAgent, threading.Lock]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, session_id: str | None) -> tuple[str, RepoAgent, threading.Lock]:
        sid = session_id or uuid.uuid4().hex[:8]
        if not valid_session_id(sid):
            raise ValueError("Identifiant de session invalide.")
        with self._lock:
            if sid not in self._sessions:
                if len(self._sessions) >= MAX_SESSIONS:
                    self._sessions.popitem(last=False)
                self._sessions[sid] = (self._factory(sid), threading.Lock())
            self._sessions.move_to_end(sid)
            agent, lock = self._sessions[sid]
        return sid, agent, lock


def make_handler(hub: Hub) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = f"repo-agent/{__version__}"

        def log_message(self, fmt: str, *args) -> None:  # journal discret, sur stderr
            print(f"[http] {self.address_string()} {fmt % args}", file=sys.stderr)

        # -- helpers
        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, obj: dict) -> None:
            self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _authorized(self) -> bool:
            if not hub.token:
                return True
            header = self.headers.get("Authorization", "")
            supplied = header.removeprefix("Bearer ").strip()
            return hmac.compare_digest(supplied.encode(), hub.token.encode())

        # -- routes
        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send(200, INDEX_HTML.encode(), "text/html; charset=utf-8")
            elif path == "/api/health":
                self._json(200, {"ok": True, "version": __version__, "model": hub.config.model})
            else:
                self._json(404, {"error": "Introuvable."})

        def do_POST(self) -> None:
            if self.path != "/api/chat":
                return self._json(404, {"error": "Introuvable."})
            if not self._authorized():
                return self._json(401, {"error": "Jeton invalide ou manquant."})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                return self._json(413, {"error": "Corps de requête invalide ou trop grand."})
            try:
                data = json.loads(self.rfile.read(length))
                message = str(data["message"]).strip()
                sid, agent, lock = hub.get(data.get("session_id"))
            except (KeyError, TypeError, ValueError):
                return self._json(400, {"error": "Requête invalide (message / session_id)."})
            if not message or len(message) > MAX_MESSAGE:
                return self._json(400, {"error": f"Message vide ou > {MAX_MESSAGE} caractères."})

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "close")
            self.end_headers()

            def emit(obj: dict) -> None:
                self.wfile.write(b"data: " + json.dumps(obj, ensure_ascii=False).encode() + b"\n\n")
                self.wfile.flush()

            with lock:
                agent.on_text = lambda t: emit({"type": "text", "text": t})
                agent.on_event = lambda e: emit(
                    {"type": "tool", "name": e["name"], "input": json.loads(json.dumps(e["input"], default=str))}
                )
                try:
                    agent.ask(message)
                    emit({"type": "done", "session_id": sid, "usage": agent.usage.as_dict()})
                except (BrokenPipeError, ConnectionResetError):
                    pass  # client parti
                except Exception as e:
                    print(f"[error] {type(e).__name__}: {e}", file=sys.stderr)
                    try:
                        emit({"type": "error", "message": f"Erreur de l'agent ({type(e).__name__})."})
                    except (BrokenPipeError, ConnectionResetError):
                        pass

    return Handler


def run(root: str, config: Config, host: str, port: int, token: str | None, insecure: bool) -> int:
    if host not in LOOPBACK and not token and not insecure:
        print("Refus : hôte non local sans jeton. Utilisez --token (ou --insecure à vos risques).", file=sys.stderr)
        return 2
    hub = Hub(root, config, token)
    httpd = ThreadingHTTPServer((host, port), make_handler(hub))
    url = f"http://{host}:{httpd.server_address[1]}"
    print(f"repo-agent web : {url}  (projet : {Path(root).resolve()})")
    if token:
        print("Accès protégé par jeton : ouvrez l'URL avec ?token=<jeton>.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt.")
    finally:
        httpd.server_close()
    return 0
