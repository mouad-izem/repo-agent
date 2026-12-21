"""Utiliser repo-agent comme bibliothèque Python.

    export ANTHROPIC_API_KEY=sk-ant-...
    python examples/programmatic.py . "Quels sont les points d'entrée du projet ?"
"""

import sys

from repo_agent import Config, RepoAgent

root = sys.argv[1] if len(sys.argv) > 1 else "."
question = sys.argv[2] if len(sys.argv) > 2 else "Résume l'architecture du projet."

agent = RepoAgent(
    root,
    Config(persist=False, max_steps=10),
    on_event=lambda e: print(f"  -> outil {e['name']}", file=sys.stderr),
)
print(agent.ask(question))
print(agent.usage.as_dict(), file=sys.stderr)
