"""Workspace file discovery for GPT-6.3 Astra & Codex repositories."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "out",
    "coverage",
    "target",
    ".next",
    ".cache",
    ".pytest_cache",
}

ASTRA_INSTRUCTION_NAMES = {
    "AGENTS.md": "agents",
    "AGENTS.override.md": "agents_override",
    "CODEX.md": "codex_md",
}

CROSS_AGENT_NAMES = {
    "CLAUDE.md": "cross_agent",
    ".cursorrules": "cross_agent",
}


@dataclass
class DiscoveredFile:
    abs_path: Path
    rel_path: str
    kind: str
    startup_loaded: bool


def discover_workspace_files(root: Path) -> list[DiscoveredFile]:
    """Discover Astra/Codex config files, skills, and cross-agent instruction files."""
    discovered: list[DiscoveredFile] = []
    root = root.resolve()

    codex_config = root / ".codex" / "config.toml"
    if codex_config.is_file():
        discovered.append(
            DiscoveredFile(
                abs_path=codex_config,
                rel_path=".codex/config.toml",
                kind="codex_config",
                startup_loaded=True,
            )
        )

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in IGNORED_DIRS and not (d.startswith(".") and d != ".codex")
        )
        current = Path(dirpath)
        rel_dir = current.relative_to(root)

        for fname in sorted(filenames):
            fpath = current / fname
            rel_path = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname

            if fname in ASTRA_INSTRUCTION_NAMES:
                kind = ASTRA_INSTRUCTION_NAMES[fname]
                is_root = str(rel_dir) == "."
                discovered.append(
                    DiscoveredFile(
                        abs_path=fpath,
                        rel_path=rel_path,
                        kind=kind,
                        startup_loaded=is_root,
                    )
                )
            elif fname == "SKILL.md":
                discovered.append(
                    DiscoveredFile(
                        abs_path=fpath,
                        rel_path=rel_path,
                        kind="skill",
                        startup_loaded=False,
                    )
                )
            elif fname in CROSS_AGENT_NAMES and str(rel_dir) == ".":
                discovered.append(
                    DiscoveredFile(
                        abs_path=fpath,
                        rel_path=rel_path,
                        kind="cross_agent",
                        startup_loaded=False,
                    )
                )

    order = {
        "agents": 0,
        "agents_override": 1,
        "codex_md": 2,
        "codex_config": 3,
        "cross_agent": 4,
        "skill": 5,
    }
    discovered.sort(key=lambda d: (order.get(d.kind, 9), d.rel_path))
    return discovered
