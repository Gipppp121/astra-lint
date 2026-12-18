"""Scaffold a clean, minimal 100/100 GPT-6.3 Astra starter workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

STARTER_AGENTS_MD = """# AGENTS.md

## Scope
- Keep changes focused on the requested task and preserve existing public interfaces.
- Keep root instructions concise; put specialized workflows in `skills/*/SKILL.md`.

## Verification
- Run `pytest` or `python3 -m unittest` before finishing any code change.
- Confirm git status has no untracked temporary files or hardcoded credentials.

## Boundaries
- Never commit or push without explicit confirmation.
- Never commit API keys, tokens, or `.env` files.
"""

STARTER_CODEX_CONFIG = """# GPT-6.3 Astra workspace configuration
model = "gpt-6.3-astra"
model_reasoning_effort = "medium"
approval_policy = "on-request"
sandbox_mode = "workspace-write"
"""

STARTER_VERIFY_SKILL = """---
name: verify
description: Run repository verification checks and summarize failures before finishing a task.
---

# Verify Skill

1. Identify the project's test and lint commands from `AGENTS.md` or manifest files.
2. Run the smallest targeted check first, then run the full test suite.
3. Report exact command exit codes and any remaining failures concisely.
"""


@dataclass
class InitResult:
    root: str
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def init_workspace(path: str | Path, force: bool = False) -> InitResult:
    """Create clean GPT-6.3 Astra starter files without overwriting unless force=True."""
    root = Path(path).resolve()
    root.mkdir(parents=True, exist_ok=True)

    targets = {
        "AGENTS.md": STARTER_AGENTS_MD,
        ".codex/config.toml": STARTER_CODEX_CONFIG,
        "skills/verify/SKILL.md": STARTER_VERIFY_SKILL,
    }

    result = InitResult(root=str(root))
    for rel_path, content in targets.items():
        abs_path = root / rel_path
        if abs_path.exists() and not force:
            result.skipped.append(rel_path)
            continue
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_text(content, encoding="utf-8")
        result.created.append(rel_path)

    return result
