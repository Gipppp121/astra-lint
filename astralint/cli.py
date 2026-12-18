"""Command-line interface for astra-lint."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from . import __version__
from .analyzer import analyze_workspace
from .fixer import fix_workspace
from .formatters import (
    format_fix_summary,
    format_json,
    format_markdown,
    format_sarif,
    format_text,
)
from .scaffold import init_workspace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="astra-lint",
        description="Static analyzer, token profiler, and auto-fixer for GPT-6.3 Astra workspaces.",
    )
    parser.add_argument("--version", action="version", version=f"astra-lint {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Analyze GPT-6.3 Astra workspace configuration")
    p_check.add_argument("path", nargs="?", default=".", help="Workspace root directory (default: .)")
    p_check.add_argument(
        "--format",
        choices=["text", "json", "sarif", "markdown"],
        default="text",
        help="Output format (default: text)",
    )
    p_check.add_argument(
        "--max-tokens",
        type=int,
        default=2000,
        help="Maximum startup token budget (default: 2000)",
    )
    p_check.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero on warnings as well as errors",
    )

    p_fix = sub.add_parser("fix", help="Auto-fix duplicate directives and filler bullets")
    p_fix.add_argument("path", nargs="?", default=".", help="Workspace root directory (default: .)")
    p_fix.add_argument(
        "--apply",
        action="store_true",
        help="Write changes to disk (default is dry-run)",
    )

    p_init = sub.add_parser("init", help="Scaffold a clean GPT-6.3 Astra starter setup")
    p_init.add_argument("path", nargs="?", default=".", help="Target directory (default: .)")
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check":
        report = analyze_workspace(args.path, max_tokens=args.max_tokens)
        if args.format == "json":
            print(format_json(report))
        elif args.format == "sarif":
            print(format_sarif(report))
        elif args.format == "markdown":
            print(format_markdown(report))
        else:
            print(format_text(report))

        if report.error_count > 0:
            return 1
        if args.strict and report.warning_count > 0:
            return 1
        return 0

    if args.command == "fix":
        summary = fix_workspace(args.path, apply=args.apply)
        print(format_fix_summary(summary))
        return 0

    if args.command == "init":
        res = init_workspace(args.path, force=args.force)
        print(f"astra-lint init ({res.root})")
        for item in res.created:
            print(f"  created  {item}")
        for item in res.skipped:
            print(f"  skipped  {item} (exists; use --force to overwrite)")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
