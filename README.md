# 🤖 repo-agent

[![CI](https://github.com/VOTRE_PSEUDO/repo-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/VOTRE_PSEUDO/repo-agent/actions)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Licence](https://img.shields.io/badge/licence-MIT-green)

**Un agent IA qui explore, analyse et relit n'importe quel dépôt de code.**
Posez une question en langage naturel, demandez une revue de votre diff avant de pousser,
ou générez un audit complet du projet — en ligne de commande, dans une interface web ou depuis Python.

Il s'appuie sur l'API Claude avec une vraie **boucle d'agent** : le modèle choisit ses outils,
observe les résultats, itère, puis répond en citant les fichiers et les lignes.

## ✨ Fonctionnalités

| | |
|---|---|
| 💬 `ask` / `chat` | Questions ponctuelles ou conversation interactive, réponses en **streaming** |
| 🔍 `review` | Revue de code d'un diff git (bugs, sécurité, tests manquants), classée par gravité |
| 📝 `report` | Audit Markdown du projet (architecture, qualité, risques, recommandations) |
| 🌐 `serve` | Interface web de chat (SSE), protégée par jeton |
| 🧠 Sessions | Historique persistant, reprise avec `--session` |
| 🧰 Outils | `list_files`, `read_file`, `search_text`, `git_status/log/diff`, `run_tests` (opt-in), `write_report` |
| 🔒 Sécurité | Confinement au projet, secrets jamais lus, Docker durci (voir [SECURITY.md](SECURITY.md)) |

## 🚀 Installation

```bash
git clone https://github.com/VOTRE_PSEUDO/repo-agent && cd repo-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env     # puis renseignez ANTHROPIC_API_KEY
```

## 🧪 Utilisation

```bash
# Poser une question (-v affiche les outils appelés)
repo-agent ask "Où est gérée l'authentification ?" --path ../mon-projet -v

# Conversation interactive, reprenable plus tard
repo-agent chat --path ../mon-projet --session audit-1

# Relire vos modifications avant de commit / de pousser
repo-agent review --path ../mon-projet              # changements en cours
repo-agent review --path ../mon-projet --staged     # changements indexés
repo-agent review --path ../mon-projet --ref main   # par rapport à main

# Audit complet -> ../mon-projet/agent_output/rapport.md
repo-agent report --path ../mon-projet

# Laisser l'agent lancer vos tests (confirmation demandée à chaque fois)
repo-agent ask "Les tests passent-ils ?" --allow-run

# Interface web
repo-agent serve --path ../mon-projet --token "$(openssl rand -hex 16)"

# Gérer les sessions
repo-agent sessions
```

### Depuis Python

```python
from repo_agent import Config, RepoAgent

agent = RepoAgent("../mon-projet", Config(persist=False))
print(agent.ask("Résume l'architecture."))
print(agent.usage.as_dict())   # tokens et appels d'outils
```

### Avec Docker

```bash
export ANTHROPIC_API_KEY=sk-ant-... REPO_AGENT_TOKEN=$(openssl rand -hex 16)
PROJECT_PATH=../mon-projet docker compose up --build
# -> http://127.0.0.1:8765/?token=<REPO_AGENT_TOKEN>
```
Le projet est monté en **lecture seule**, le conteneur tourne sans privilèges.

## ⚙️ Configuration

| Variable | Rôle | Défaut |
|---|---|---|
| `ANTHROPIC_API_KEY` | Clé API (obligatoire) | – |
| `REPO_AGENT_MODEL` | Modèle Claude | `claude-sonnet-4-6` |
| `REPO_AGENT_TEST_CMD` | Commande de tests de `run_tests` | `pytest -q` |
| `REPO_AGENT_HOME` | Dossier des sessions | `~/.repo_agent` |
| `REPO_AGENT_TOKEN` | Jeton de l'interface web | – |

Un fichier `.env` dans le dossier courant est chargé automatiquement.

## 🏗️ Architecture

```
src/repo_agent/
├── agent.py    # boucle d'agent : appel modèle (streaming) → outils → réponse
├── tools.py    # outils, schémas JSON et garde-fous de sécurité
├── memory.py   # persistance des sessions (JSON, écriture atomique)
├── config.py   # configuration et chargement du .env
├── cli.py      # ask · chat · review · report · serve · sessions
├── server.py   # serveur HTTP (stdlib) : API SSE + interface
└── web_ui.py   # page de chat
tests/          # 42 tests, sans réseau (faux client Anthropic)
```

Détails dans [docs/architecture.md](docs/architecture.md).

## ✅ Développement

```bash
make install   # dépendances de dev
make test      # pytest
make lint      # ruff
```

Les tests n'appellent jamais l'API : un faux client rejoue des réponses scriptées.
Voir [CONTRIBUTING.md](CONTRIBUTING.md).

## 🗺️ Pistes d'évolution

- Outils MCP (connexion à des serveurs d'outils externes)
- Édition de fichiers avec validation par diff
- Sorties structurées (JSON) pour l'intégration CI : commenter automatiquement les PR
- Indexation sémantique pour les très gros dépôts

## 📄 Licence

[MIT](LICENSE)
