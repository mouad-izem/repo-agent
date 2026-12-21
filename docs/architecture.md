# Architecture

## Boucle d'agent (`agent.py`)

```
question ─▶ messages.stream(system, tools, messages)
                 │
                 ├─ stop_reason = "end_turn"  ─▶ réponse finale
                 └─ stop_reason = "tool_use"
                        │  pour chaque tool_use : ToolBox.dispatch(name, input)
                        │  (une erreur d'outil devient un tool_result avec is_error=true)
                        └─ ajoute les tool_result à l'historique ─▶ nouvel appel
```

Choix de conception :

- **Streaming** : le texte est émis au fil de l'eau via `on_text` (CLI et SSE).
- **Historique JSON pur** : les blocs du SDK sont convertis en dicts, donc persistables et rejouables.
- **Cohérence** : en cas d'erreur, l'historique est restauré (pas de `tool_use` orphelin).
- **Limites** : `max_steps` borne la boucle ; `max_tool_output` borne la taille de chaque résultat d'outil.
- **Cache de prompt** : le prompt système (donc les outils) est marqué `cache_control` pour réduire coûts et latence.
- **Observabilité** : `Usage` cumule tokens, appels API et appels d'outils.

## Outils (`tools.py`)

Chaque outil = une méthode de `ToolBox` + un schéma JSON dans `ALL_SCHEMAS`.
`dispatch` refuse tout outil absent de `schemas` (ex. `run_tests` quand `allow_run=False`).

### Ajouter un outil

1. Écrire la méthode dans `ToolBox` (lever `ToolError` pour les erreurs attendues).
2. Déclarer son schéma dans `ALL_SCHEMAS`.
3. Ajouter des tests, dont les cas d'abus (chemin hors projet, arguments invalides).
4. Documenter l'impact sécurité dans `SECURITY.md`.

## Sessions (`memory.py`)

Un fichier JSON par session dans `$REPO_AGENT_HOME/sessions/`, écrit de façon atomique.
Les identifiants sont restreints à `[A-Za-z0-9_-]{1,64}` (pas de path traversal).

## Serveur web (`server.py`)

`ThreadingHTTPServer` de la bibliothèque standard, sans dépendance :

- `GET /` page de chat · `GET /api/health`
- `POST /api/chat` `{message, session_id?}` → flux SSE : `text`, `tool`, `done`, `error`
- un verrou par session ; 50 sessions en mémoire maximum ; corps limité à 64 Ko
- `run_tests` est toujours désactivé côté web
