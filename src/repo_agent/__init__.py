"""repo-agent : un agent IA qui explore, analyse et relit un dépôt de code."""

from .agent import RepoAgent
from .config import Config

__version__ = "0.2.0"
__all__ = ["Config", "RepoAgent", "__version__"]
