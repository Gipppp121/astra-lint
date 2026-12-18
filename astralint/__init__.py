"""astra-lint: Static analyzer, token profiler, and auto-fixer for GPT-6.3 Astra workspaces."""

__version__ = "0.1.0"

from .analyzer import analyze_workspace
from .fixer import fix_workspace
from .scaffold import init_workspace

__all__ = ["__version__", "analyze_workspace", "fix_workspace", "init_workspace"]
