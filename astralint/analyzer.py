"""Workspace analysis orchestrator for astra-lint."""

from __future__ import annotations

from pathlib import Path

from .discovery import discover_workspace_files
from .models import AnalysisReport, FileProfile
from .rules import (
    check_as001_token_budget,
    check_as002_dead_paths,
    check_as003_undefined_scripts,
    check_as004_conflicts,
    check_as005_duplicates,
    check_as006_fillers,
    check_as007_skills,
    check_as008_codex_config,
    check_as009_verification_command,
    check_as010_secrets,
    check_as011_monolithic_root,
    check_as012_broken_links,
)
from .tokenizer import estimate_tokens


def analyze_workspace(path: str | Path, max_tokens: int = 2000) -> AnalysisReport:
    """Discover and analyze GPT-6.3 Astra configuration files under path."""
    root = Path(path).resolve()
    discovered = discover_workspace_files(root)

    contents: dict[str, str] = {}
    profiles: list[FileProfile] = []

    for df in discovered:
        try:
            text = df.abs_path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        contents[df.rel_path] = text
        profiles.append(
            FileProfile(
                path=df.rel_path,
                kind=df.kind,
                tokens=estimate_tokens(text),
                lines=len(text.splitlines()),
                startup_loaded=df.startup_loaded,
            )
        )

    findings = []
    findings.extend(check_as001_token_budget(profiles, max_tokens=max_tokens))
    findings.extend(check_as002_dead_paths(root, discovered, contents))
    findings.extend(check_as003_undefined_scripts(root, discovered, contents))
    findings.extend(check_as004_conflicts(discovered, contents))
    findings.extend(check_as005_duplicates(discovered, contents))
    findings.extend(check_as006_fillers(discovered, contents))
    findings.extend(check_as007_skills(discovered, contents))
    findings.extend(check_as008_codex_config(discovered, contents))
    findings.extend(check_as009_verification_command(discovered, contents))
    findings.extend(check_as010_secrets(discovered, contents))
    findings.extend(check_as011_monolithic_root(discovered, contents))
    findings.extend(check_as012_broken_links(discovered, contents))

    findings.sort(
        key=lambda f: (0 if f.severity.value == "error" else 1, f.file, f.line, f.rule_id)
    )

    return AnalysisReport(
        root=str(root),
        files=profiles,
        findings=findings,
        max_tokens=max_tokens,
    )
