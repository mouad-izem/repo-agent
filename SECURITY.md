# Sécurité

## Modèle de menace

Un agent qui lit du code lit aussi du contenu **non fiable** (commentaires, README, fichiers de tiers)
pouvant contenir des instructions malveillantes (*prompt injection*). Le projet limite donc ce que
l'agent peut **faire**, quoi qu'il lise :

| Risque | Mesure |
|---|---|
| Sortie du projet (`../`, liens symboliques) | Chemins résolus et vérifiés ; symlinks ignorés à la recherche |
| Fuite de secrets | `.env`, clés privées, `.npmrc`… jamais lus ni indexés ; clé API retirée de l'environnement des tests |
| Exécution de code | `run_tests` désactivé par défaut, confirmation à chaque appel, jamais disponible via le web |
| Injection d'arguments git | Références validées, pas de shell, git en lecture seule |
| Écriture | Uniquement dans `agent_output/`, noms de fichiers restreints |
| Exposition réseau | Serveur sur 127.0.0.1 ; hôte public refusé sans jeton ; jeton comparé en temps constant |
| Coûts / boucles | `max_steps`, sorties d'outils tronquées, corps de requête limité |

## Limites connues

- Le contenu lu (hors fichiers sensibles) est envoyé à l'API Anthropic : n'analysez pas de code
  que vous n'avez pas le droit de partager.
- `run_tests` exécute du code du projet : n'activez `--allow-run` que sur du code de confiance.
- Le serveur web n'a pas de TLS : placez-le derrière un reverse proxy HTTPS si exposé.

## Signaler une vulnérabilité

Ouvrez un [avis de sécurité privé](../../security/advisories/new) sur GitHub plutôt qu'une issue publique.
