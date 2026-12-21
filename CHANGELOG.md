# Changelog

Format basé sur [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnement [SemVer](https://semver.org/lang/fr/).

## [0.2.0] - 2026-12-21
### Ajouté
- Réponses en streaming et mise en cache du prompt système.
- Sessions persistantes (`--session`, `repo-agent sessions`).
- Outils `git_status`, `git_log`, `git_diff` (lecture seule) et `run_tests` (opt-in, avec confirmation).
- Commandes `review` (revue de diff) et `report` (audit Markdown).
- Interface web avec streaming SSE (`repo-agent serve`), protégée par jeton.
- Dockerfile, docker-compose durci, CI (lint + tests 3.10 à 3.13), release automatisée.

### Sécurité
- Fichiers sensibles (.env, clés) jamais lus ; liens symboliques ignorés ; arguments git validés.

## [0.1.0]
- Première version : boucle d'agent et outils de lecture.
