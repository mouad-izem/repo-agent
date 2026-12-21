"""Configuration (variables d'environnement, fichier .env, valeurs par défaut)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODEL = "claude-sonnet-4-6"


def load_dotenv(path: str | Path = ".env") -> None:
    """Charge un fichier .env minimal (KEY=VALUE) sans écraser l'environnement existant."""
    p = Path(path)
    if not p.is_file():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip("'\"")
        if key:
            os.environ.setdefault(key, value)


def home_dir() -> Path:
    """Dossier de données de l'application (sessions)."""
    return Path(os.getenv("REPO_AGENT_HOME", Path.home() / ".repo_agent"))


@dataclass
class Config:
    model: str = field(default_factory=lambda: os.getenv("REPO_AGENT_MODEL", DEFAULT_MODEL))
    max_steps: int = 15
    max_tokens: int = 4096
    max_tool_output: int = 12_000
    allow_run: bool = False
    test_command: str = field(default_factory=lambda: os.getenv("REPO_AGENT_TEST_CMD", "pytest -q"))
    test_timeout: int = 120
    persist: bool = True
    sessions_dir: Path = field(default_factory=lambda: home_dir() / "sessions")
