"""Outils de l'agent : lecture du code, git en lecture seule, exécution de tests (opt-in).

Principes de sécurité :
- tout chemin est résolu et doit rester dans la racine du projet (anti path traversal) ;
- les fichiers sensibles (.env, clés privées…) ne sont jamais lus ;
- git est utilisé en lecture seule, avec des arguments validés (pas de shell) ;
- l'exécution des tests est désactivée par défaut et demande une confirmation ;
- l'écriture n'est possible que dans ``agent_output/``.
"""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

from .config import Config

IGNORED_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".idea", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", "agent_output",
}  # fmt: skip
OUTPUT_DIR = "agent_output"
MAX_FILE_BYTES = 2_000_000
SENSITIVE_NAMES = {"id_rsa", "id_ed25519", "id_ecdsa", ".npmrc", ".pypirc", ".netrc", "credentials"}
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".kdbx")
ENV_ALLOWED = {".env.example", ".env.sample", ".env.template"}
REF_RE = re.compile(r"^[A-Za-z0-9_./~^@-]+$")


class ToolError(Exception):
    """Erreur d'outil : renvoyée à l'agent comme résultat d'erreur (pas une exception fatale)."""


def is_sensitive(path: Path) -> bool:
    name = path.name.lower()
    if name in ENV_ALLOWED:
        return False
    return name in SENSITIVE_NAMES or name.startswith(".env") or name.endswith(SENSITIVE_SUFFIXES)


def _int(value: object, default: int, low: int, high: int) -> int:
    if value is None:
        return default
    try:
        number = int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        raise ToolError(f"Entier attendu, reçu : {value!r}") from None
    return max(low, min(high, number))


def _schema(name: str, description: str, properties: dict | None = None, required=None) -> dict:
    schema: dict = {"type": "object", "properties": properties or {}}
    if required:
        schema["required"] = required
    return {"name": name, "description": description, "input_schema": schema}


_PATH = {"type": "string", "description": "Chemin relatif à la racine du projet."}

ALL_SCHEMAS = [
    _schema(
        "list_files",
        "Liste les fichiers et dossiers d'un répertoire (dossiers d'abord).",
        {
            "path": {**_PATH, "description": "Dossier à lister (défaut : racine)."},
            "depth": {"type": "integer", "description": "Profondeur 1 à 4 (défaut 1)."},
            "max_entries": {"type": "integer", "description": "Entrées max (défaut 200)."},
        },
    ),
    _schema(
        "read_file",
        "Lit un fichier texte avec numéros de ligne. Utiliser start_line/end_line pour les gros fichiers.",
        {
            "path": _PATH,
            "start_line": {"type": "integer", "description": "Première ligne (défaut 1)."},
            "end_line": {"type": "integer", "description": "Dernière ligne (défaut : fin)."},
        },
        ["path"],
    ),
    _schema(
        "search_text",
        "Recherche une expression régulière Python dans les fichiers texte du projet.",
        {
            "pattern": {"type": "string", "description": "Expression régulière."},
            "path": {**_PATH, "description": "Sous-dossier (défaut : racine)."},
            "glob": {"type": "string", "description": "Filtre sur le nom de fichier, ex. *.py"},
            "max_results": {"type": "integer", "description": "Résultats max (défaut 50)."},
        },
        ["pattern"],
    ),
    _schema(
        "git_status",
        "Affiche l'état git (fichiers modifiés, non suivis) au format court.",
    ),
    _schema(
        "git_log",
        "Affiche l'historique git récent (une ligne par commit).",
        {
            "max_count": {"type": "integer", "description": "Nombre de commits (défaut 20, max 100)."},
            "path": {**_PATH, "description": "Limiter à un fichier ou dossier."},
        },
    ),
    _schema(
        "git_diff",
        "Affiche un diff git : modifications en cours, indexées (staged) ou par rapport à une référence.",
        {
            "ref": {"type": "string", "description": "Référence git (branche, tag, commit), ex. main."},
            "staged": {"type": "boolean", "description": "Diff des changements indexés."},
            "path": {**_PATH, "description": "Limiter à un fichier ou dossier."},
        },
    ),
    _schema(
        "run_tests",
        "Lance la commande de tests du projet (demande une confirmation à l'utilisateur).",
        {"target": {**_PATH, "description": "Fichier ou dossier de tests (optionnel)."}},
    ),
    _schema(
        "write_report",
        f"Écrit un fichier (ex. rapport Markdown) dans '{OUTPUT_DIR}/' uniquement.",
        {
            "filename": {"type": "string", "description": "Nom simple, ex. rapport.md"},
            "content": {"type": "string", "description": "Contenu du fichier."},
        },
        ["filename", "content"],
    ),
]


class ToolBox:
    def __init__(
        self,
        root: str | Path,
        config: Config | None = None,
        confirm: Callable[[str], bool] | None = None,
    ):
        self.config = config or Config()
        self.confirm = confirm
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise ToolError(f"Dossier introuvable : {self.root}")

    @property
    def schemas(self) -> list[dict]:
        return [s for s in ALL_SCHEMAS if s["name"] != "run_tests" or self.config.allow_run]

    # ------------------------------------------------------------------ utilitaires
    def _resolve(self, rel: str | None) -> Path:
        p = (self.root / (rel or ".")).resolve()
        if p != self.root and self.root not in p.parents:
            raise ToolError("Accès refusé : chemin hors du projet.")
        return p

    def _rel(self, p: Path) -> str:
        return p.relative_to(self.root).as_posix()

    def _iter_files(self, base: Path) -> Iterator[Path]:
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            for name in sorted(filenames):
                p = Path(dirpath) / name
                if not p.is_symlink():
                    yield p

    def _git(self, *args: str, timeout: int = 15) -> str:
        try:
            r = subprocess.run(
                ["git", "-C", str(self.root), *args],
                capture_output=True, text=True, timeout=timeout, check=False,
            )  # fmt: skip
        except FileNotFoundError:
            raise ToolError("git n'est pas installé.") from None
        except subprocess.TimeoutExpired:
            raise ToolError("git : délai dépassé.") from None
        if r.returncode != 0:
            raise ToolError(r.stderr.strip() or "git a échoué (dépôt git ?).")
        return r.stdout

    def _clip(self, text: str) -> str:
        limit = self.config.max_tool_output
        if len(text) > limit:
            return text[:limit] + f"\n... (sortie tronquée à {limit} caractères)"
        return text

    # ------------------------------------------------------------------ outils fichiers
    def list_files(self, path: str = ".", depth: int = 1, max_entries: int = 200) -> str:
        base = self._resolve(path)
        if not base.is_dir():
            raise ToolError(f"Pas un dossier : {path}")
        max_depth = _int(depth, 1, 1, 4)
        cap = _int(max_entries, 200, 1, 1000)
        out: list[str] = []

        def walk(directory: Path, level: int) -> bool:
            for p in sorted(directory.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if p.name in IGNORED_DIRS:
                    continue
                if len(out) >= cap:
                    out.append("... (tronqué)")
                    return True
                out.append(self._rel(p) + ("/" if p.is_dir() else ""))
                if p.is_dir() and not p.is_symlink() and level < max_depth and walk(p, level + 1):
                    return True
            return False

        walk(base, 1)
        return "\n".join(out) or "(vide)"

    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> str:
        p = self._resolve(path)
        if not p.is_file():
            raise ToolError(f"Fichier introuvable : {path}")
        if is_sensitive(p):
            raise ToolError("Fichier sensible : lecture refusée.")
        if p.stat().st_size > MAX_FILE_BYTES:
            raise ToolError("Fichier trop volumineux (> 2 Mo).")
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            raise ToolError("Fichier binaire ou non UTF-8.") from None
        if not lines:
            return "(fichier vide)"
        start = _int(start_line, 1, 1, 10**9)
        end = _int(end_line, len(lines), 1, 10**9) if end_line else len(lines)
        if start > len(lines):
            raise ToolError(f"start_line dépasse la fin du fichier ({len(lines)} lignes).")
        end = min(end, len(lines))
        width = len(str(end))
        body = "\n".join(f"{i:>{width}} | {lines[i - 1]}" for i in range(start, end + 1))
        if end < len(lines):
            body += f"\n... ({len(lines)} lignes au total)"
        return body

    def search_text(
        self, pattern: str, path: str = ".", glob: str | None = None, max_results: int = 50
    ) -> str:
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"Regex invalide : {e}") from None
        base = self._resolve(path)
        cap = _int(max_results, 50, 1, 500)
        results: list[str] = []
        for f in self._iter_files(base if base.is_dir() else base.parent):
            if base.is_file() and f != base:
                continue
            if is_sensitive(f) or (glob and not fnmatch.fnmatch(f.name, glob)):
                continue
            try:
                if f.stat().st_size > MAX_FILE_BYTES:
                    continue
                lines = f.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(lines, 1):
                if rx.search(line):
                    results.append(f"{self._rel(f)}:{i}: {line.strip()[:200]}")
                    if len(results) >= cap:
                        return "\n".join(results) + "\n... (tronqué)"
        return "\n".join(results) or "Aucun résultat."

    def write_report(self, filename: str, content: str) -> str:
        if not re.fullmatch(r"[\w][\w.-]{0,100}", filename or ""):
            raise ToolError("Nom de fichier invalide (lettres, chiffres, _ . - uniquement).")
        if len(content) > 500_000:
            raise ToolError("Contenu trop volumineux.")
        out_dir = self._resolve(OUTPUT_DIR)
        out_dir.mkdir(exist_ok=True)
        (out_dir / filename).write_text(content, encoding="utf-8")
        return f"Écrit : {OUTPUT_DIR}/{filename}"

    # ------------------------------------------------------------------ outils git
    def git_status(self) -> str:
        return self._git("status", "--short", "--branch") or "(rien à signaler)"

    def git_log(self, max_count: int = 20, path: str | None = None) -> str:
        args = ["log", "--oneline", "--decorate", f"-n{_int(max_count, 20, 1, 100)}"]
        if path:
            args += ["--", self._rel(self._resolve(path))]
        return self._git(*args) or "(aucun commit)"

    def git_diff(self, ref: str | None = None, staged: bool = False, path: str | None = None) -> str:
        args = ["diff", "--no-color"]
        if staged:
            args.append("--cached")
        if ref:
            if ref.startswith("-") or not REF_RE.match(ref):
                raise ToolError("Référence git invalide.")
            args.append(ref)
        if path:
            args += ["--", self._rel(self._resolve(path))]
        return self._git(*args, timeout=30) or "(aucune différence)"

    # ------------------------------------------------------------------ tests (opt-in)
    def run_tests(self, target: str | None = None) -> str:
        if not self.config.allow_run:
            raise ToolError("run_tests est désactivé (option --allow-run).")
        cmd = shlex.split(self.config.test_command)
        if target:
            cmd.append(self._rel(self._resolve(target)))
        printable = shlex.join(cmd)
        if self.confirm is None or not self.confirm(printable):
            raise ToolError("Exécution refusée par l'utilisateur.")
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        try:
            r = subprocess.run(
                cmd, cwd=self.root, capture_output=True, text=True, env=env,
                timeout=self.config.test_timeout, check=False,
            )  # fmt: skip
        except FileNotFoundError:
            raise ToolError(f"Commande introuvable : {cmd[0]}") from None
        except subprocess.TimeoutExpired:
            raise ToolError(f"Tests interrompus après {self.config.test_timeout} s.") from None
        output = (r.stdout + r.stderr)[-6000:]
        return f"Code de sortie : {r.returncode}\n{output}"

    # ------------------------------------------------------------------ dispatch
    def dispatch(self, name: str, args: dict) -> str:
        if name not in {s["name"] for s in self.schemas}:
            raise ToolError(f"Outil inconnu ou désactivé : {name}")
        if not isinstance(args, dict):
            raise ToolError("Arguments invalides.")
        try:
            return self._clip(getattr(self, name)(**args))
        except TypeError as e:
            raise ToolError(f"Arguments invalides : {e}") from None
