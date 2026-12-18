"""Safe auto-fixer for GPT-6.3 Astra instruction files (AS005, AS006, blank-line trim)."""

from __future__ import annotations

from pathlib import Path

from .discovery import discover_workspace_files
from .models import FileFixResult, FixSummary
from .rules import is_filler_bullet, normalize_directive
from .tokenizer import estimate_tokens


def fix_workspace(path: str | Path, apply: bool = False) -> FixSummary:
    """Remove duplicate directives (AS005), filler bullets (AS006), and blank-line bloat.

    Dry-run by default; pass apply=True to write cleaned files in place.
    """
    root = Path(path).resolve()
    discovered = discover_workspace_files(root)
    seen_directives: set[str] = set()
    results: list[FileFixResult] = []

    for df in discovered:
        if df.kind not in ("agents", "agents_override", "codex_md", "skill"):
            continue
        original = df.abs_path.read_text(encoding="utf-8")
        tokens_before = estimate_tokens(original)

        new_lines: list[str] = []
        in_fence = False
        removed_dups = 0
        removed_fillers = 0
        trimmed_blanks = 0
        consecutive_blanks = 0

        for line in original.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                in_fence = not in_fence
                consecutive_blanks = 0
                new_lines.append(line)
                continue

            if not in_fence:
                if is_filler_bullet(line):
                    removed_fillers += 1
                    continue

                if df.kind in ("agents", "agents_override", "codex_md"):
                    norm = normalize_directive(line)
                    if norm:
                        if norm in seen_directives:
                            removed_dups += 1
                            continue
                        seen_directives.add(norm)

                if stripped == "":
                    consecutive_blanks += 1
                    if consecutive_blanks > 1:
                        trimmed_blanks += 1
                        continue
                else:
                    consecutive_blanks = 0

            new_lines.append(line.rstrip())

        while new_lines and new_lines[-1] == "":
            new_lines.pop()
            trimmed_blanks += 1

        updated = "\n".join(new_lines) + ("\n" if new_lines else "")
        tokens_after = estimate_tokens(updated)

        changed = updated != original
        if apply and changed:
            df.abs_path.write_text(updated, encoding="utf-8")

        results.append(
            FileFixResult(
                path=df.rel_path,
                tokens_before=tokens_before,
                tokens_after=tokens_after,
                removed_duplicates=removed_dups,
                removed_fillers=removed_fillers,
                trimmed_blank_lines=trimmed_blanks,
                applied=apply and changed,
            )
        )

    return FixSummary(root=str(root), applied=apply, files=results)
