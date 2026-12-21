"""Persistance des sessions (historique de conversation) au format JSON."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def valid_session_id(session_id: str) -> bool:
    return bool(SESSION_ID_RE.match(session_id or ""))


class SessionStore:
    def __init__(self, directory: str | Path):
        self.dir = Path(directory)

    def _path(self, session_id: str) -> Path:
        if not valid_session_id(session_id):
            raise ValueError("Identifiant de session invalide.")
        return self.dir / f"{session_id}.json"

    def save(self, session_id: str, messages: list[dict], meta: dict | None = None) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self._path(session_id)
        payload = {"id": session_id, "updated": time.time(), **(meta or {}), "messages": messages}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)  # écriture atomique

    def load(self, session_id: str) -> dict | None:
        path = self._path(session_id)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None

    def list(self) -> list[dict]:
        if not self.dir.is_dir():
            return []
        items = []
        for p in self.dir.glob("*.json"):
            data = self.load(p.stem)
            if data:
                first = next((m["content"] for m in data.get("messages", [])
                              if m.get("role") == "user" and isinstance(m.get("content"), str)), "")
                items.append({"id": data["id"], "updated": data.get("updated", 0),
                              "root": data.get("root", ""), "preview": first[:80]})  # fmt: skip
        return sorted(items, key=lambda i: i["updated"], reverse=True)

    def delete(self, session_id: str) -> bool:
        path = self._path(session_id)
        if path.is_file():
            path.unlink()
            return True
        return False
