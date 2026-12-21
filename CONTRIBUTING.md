# Contribuer

1. Forkez puis créez une branche : `git checkout -b feat/mon-idee`
2. `make install` puis codez
3. `make lint && make test` doivent passer
4. Ouvrez une PR en remplissant le modèle

## Règles

- **Tests obligatoires**, sans réseau : utilisez `tests/fakes.py` pour simuler l'API.
- Tout nouvel outil de l'agent doit inclure des tests d'abus (voir `tests/test_tools.py`).
- Ne committez jamais de clé API (`pre-commit install` active la détection de clés privées).
- Messages de commit clairs, un changement logique par commit ; mettez à jour `CHANGELOG.md`.
