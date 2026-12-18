"""Output formatters for astra-lint: text, json, sarif, markdown."""

from __future__ import annotations

import json
from typing import Any

from . import __version__
from .models import AnalysisReport, FixSummary, Severity
from .rules import RULE_META


def format_text(report: AnalysisReport) -> str:
    lines: list[str] = []
    lines.append(
        f"astra-lint v{__version__}  |  Score {report.score}/100 ({report.grade})  |  "
        f"Startup {report.startup_tokens} tok  |  Issues {report.error_count} err / {report.warning_count} warn"
    )
    lines.append("")
    lines.append("CONTEXT PROFILE")
    if not report.files:
        lines.append("  (no Astra configuration files found)")
    else:
        max_name = max(len(f.path) for f in report.files)
        for fp in report.files:
            pct = round((fp.tokens / report.max_tokens) * 100) if report.max_tokens else 0
            tag = "startup" if fp.startup_loaded else "on-demand"
            lines.append(f"  {fp.path.ljust(max_name)}  {fp.tokens:>4} tok  ({pct:>2}%)  [{tag}]")

    lines.append("")
    lines.append(f"DIAGNOSTICS ({len(report.findings)})")
    if not report.findings:
        lines.append("  No issues found.")
    else:
        for f in report.findings:
            sev = "ERR" if f.severity == Severity.ERROR else "WRN"
            fix_tag = " [fixable]" if f.fixable else ""
            lines.append(f"  {sev}  {f.rule_id}  {f.file}:{f.line}  {f.message}{fix_tag}")
    return "\n".join(lines)


def format_json(report: AnalysisReport) -> str:
    return json.dumps(report.to_dict(), indent=2)


def format_sarif(report: AnalysisReport) -> str:
    rules_arr: list[dict[str, Any]] = []
    for rule_id, (short_desc, full_desc) in sorted(RULE_META.items()):
        rules_arr.append(
            {
                "id": rule_id,
                "shortDescription": {"text": short_desc},
                "fullDescription": {"text": full_desc},
            }
        )

    results_arr: list[dict[str, Any]] = []
    for f in report.findings:
        results_arr.append(
            {
                "ruleId": f.rule_id,
                "level": "error" if f.severity == Severity.ERROR else "warning",
                "message": {"text": f.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f.file},
                            "region": {"startLine": max(1, f.line)},
                        }
                    }
                ],
            }
        )

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "astra-lint",
                        "version": __version__,
                        "informationUri": "https://github.com/Gipppp121/astra-lint",
                        "rules": rules_arr,
                    }
                },
                "results": results_arr,
            }
        ],
    }
    return json.dumps(sarif, indent=2)


def format_markdown(report: AnalysisReport) -> str:
    lines: list[str] = []
    lines.append(f"## astra-lint Report — {report.score}/100 ({report.grade})")
    lines.append("")
    lines.append(
        f"- **Startup Context:** {report.startup_tokens} / {report.max_tokens} tokens"
    )
    lines.append(f"- **Issues:** {report.error_count} errors, {report.warning_count} warnings")
    lines.append("")
    if report.files:
        lines.append("### Context Profile")
        lines.append("")
        lines.append("| File | Kind | Tokens | Scope |")
        lines.append("| --- | --- | ---: | --- |")
        for fp in report.files:
            scope = "startup" if fp.startup_loaded else "on-demand"
            lines.append(f"| `{fp.path}` | {fp.kind} | {fp.tokens} | {scope} |")
        lines.append("")

    lines.append("### Diagnostics")
    lines.append("")
    if not report.findings:
        lines.append("No issues found.")
    else:
        lines.append("| Severity | Rule | Location | Message |")
        lines.append("| --- | --- | --- | --- |")
        for f in report.findings:
            sev = "ERROR" if f.severity == Severity.ERROR else "WARN"
            lines.append(f"| {sev} | `{f.rule_id}` | `{f.file}:{f.line}` | {f.message} |")
    return "\n".join(lines)


def format_fix_summary(summary: FixSummary) -> str:
    mode = "APPLIED" if summary.applied else "DRY-RUN"
    lines = [f"astra-lint fix ({mode})"]
    for fr in summary.files:
        if fr.tokens_saved > 0 or fr.removed_duplicates or fr.removed_fillers or fr.trimmed_blank_lines:
            lines.append(
                f"  {fr.path}: {fr.tokens_before} -> {fr.tokens_after} tok "
                f"(saved {fr.tokens_saved} tok; -{fr.removed_duplicates} dup, -{fr.removed_fillers} filler, -{fr.trimmed_blank_lines} blank)"
            )
    lines.append(
        f"Total: {summary.tokens_before} -> {summary.tokens_after} tok "
        f"(saved {summary.tokens_saved} tok, -{summary.percent_saved}%)"
    )
    if not summary.applied and summary.tokens_saved > 0:
        lines.append("Re-run with --apply to write changes.")
    return "\n".join(lines)
