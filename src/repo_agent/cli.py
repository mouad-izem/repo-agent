"""Interface en ligne de commande : ask, chat, review, report, serve, sessions."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .agent import RepoAgent
from .config import Config, load_dotenv
from .memory import SessionStore


def _common() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--path", default=".", help="Dossier du projet à analyser (défaut : .).")
    p.add_argument("--model", help="Modèle Claude (défaut : $REPO_AGENT_MODEL ou claude-sonnet-4-6).")
    p.add_argument("--max-steps", type=int, default=15, help="Étapes max de la boucle d'agent.")
    p.add_argument("-v", "--verbose", action="store_true", help="Affiche les appels d'outils.")
    return p


def _agent_opts() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--session", help="Identifiant de session à créer ou reprendre.")
    p.add_argument("--no-save", action="store_true", help="Ne pas enregistrer la session.")
    p.add_argument("--allow-run", action="store_true", help="Autorise l'outil run_tests (avec confirmation).")
    p.add_argument("-y", "--yes", action="store_true", help="Confirme automatiquement l'exécution des tests.")
    return p


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="repo-agent", description="Agent IA pour explorer et relire un dépôt.")
    parser.add_argument("--version", action="version", version=f"repo-agent {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    common, opts = _common(), _agent_opts()

    ask = sub.add_parser("ask", parents=[common, opts], help="Poser une question sur le projet.")
    ask.add_argument("question")

    sub.add_parser("chat", parents=[common, opts], help="Conversation interactive.")

    review = sub.add_parser("review", parents=[common, opts], help="Revue de code d'un diff git.")
    review.add_argument("--ref", help="Comparer à une référence (ex. main).")
    review.add_argument("--staged", action="store_true", help="Relire les changements indexés.")

    report = sub.add_parser("report", parents=[common, opts], help="Générer un rapport d'audit Markdown.")
    report.add_argument("--filename", default="rapport.md", help="Nom du fichier (dans agent_output/).")

    serve = sub.add_parser("serve", parents=[common], help="Lancer l'interface web.")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--token", help="Jeton d'accès (ou $REPO_AGENT_TOKEN).")
    serve.add_argument("--insecure", action="store_true", help="Autorise un hôte non local sans jeton.")

    sessions = sub.add_parser("sessions", help="Lister ou supprimer les sessions enregistrées.")
    sessions.add_argument("--delete", metavar="ID", help="Supprimer une session.")
    return parser


def _make_config(args: argparse.Namespace) -> Config:
    cfg = Config(max_steps=args.max_steps, allow_run=getattr(args, "allow_run", False))
    if args.model:
        cfg.model = args.model
    if getattr(args, "no_save", False):
        cfg.persist = False
    return cfg


def _make_agent(args: argparse.Namespace) -> RepoAgent:
    def confirm(cmd: str) -> bool:
        if args.yes:
            return True
        answer = input(f"\n⚠️  L'agent veut exécuter : {cmd}\n   Autoriser ? [o/N] ")
        return answer.strip().lower() in {"o", "oui", "y", "yes"}

    def on_event(e: dict) -> None:
        if args.verbose and e["type"] == "tool":
            print(f"\n  🔧 [{e['step']}] {e['name']} {e['input']}", file=sys.stderr)

    return RepoAgent(
        args.path, _make_config(args), session_id=args.session, on_event=on_event,
        on_text=lambda t: print(t, end="", flush=True), confirm=confirm,
    )  # fmt: skip


REVIEW_PROMPT = (
    "Fais une revue de code des modifications git{scope}. Utilise git_diff puis lis les fichiers "
    "concernés si nécessaire. Classe les remarques par gravité (critique, important, mineur), "
    "cite chemin:ligne et propose un correctif pour chaque point. Termine par un verdict."
)
REPORT_PROMPT = (
    "Réalise un audit du projet et écris-le avec write_report dans '{filename}'. Sections : "
    "1) Vue d'ensemble et architecture, 2) Stack et dépendances, 3) Qualité du code et des tests, "
    "4) Risques de sécurité, 5) Dette technique, 6) Recommandations priorisées. "
    "Appuie-toi sur des fichiers réels que tu as lus."
)


def _run_agent_command(args: argparse.Namespace) -> int:
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Erreur : ANTHROPIC_API_KEY n'est pas défini (voir .env.example).", file=sys.stderr)
        return 2
    agent = _make_agent(args)
    if args.command == "ask":
        agent.ask(args.question)
    elif args.command == "review":
        scope = (f" par rapport à {args.ref}" if args.ref else "") + (" (indexées)" if args.staged else "")
        hint = f" ref={args.ref}" if args.ref else ""
        hint += " staged=true" if args.staged else ""
        agent.ask(REVIEW_PROMPT.format(scope=scope) + (f" Paramètres git_diff :{hint}." if hint else ""))
    elif args.command == "report":
        agent.ask(REPORT_PROMPT.format(filename=args.filename))
    else:
        return _chat(agent)
    print()
    if args.verbose:
        print(f"\n[session {agent.session_id}] {agent.usage.as_dict()}", file=sys.stderr)
    return 0


def _chat(agent: RepoAgent) -> int:
    print(f"repo-agent — session {agent.session_id} — /exit, /reset, /usage")
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if q in {"/exit", "/quit"}:
            return 0
        if q == "/reset":
            agent.reset()
            print("Historique effacé.")
        elif q == "/usage":
            print(agent.usage.as_dict())
        elif q:
            agent.ask(q)
            print()


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "sessions":
            store = SessionStore(Config().sessions_dir)
            if args.delete:
                print("Supprimée." if store.delete(args.delete) else "Session introuvable.")
            for s in store.list():
                print(f"{s['id']:<10} {s['root']:<40} {s['preview']}")
            return 0
        if args.command == "serve":
            from .server import run

            token = args.token or os.getenv("REPO_AGENT_TOKEN")
            return run(args.path, _make_config(args), args.host, args.port, token, args.insecure)
        return _run_agent_command(args)
    except KeyboardInterrupt:
        print("\nInterrompu.", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"\nErreur : {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
