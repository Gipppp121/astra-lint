"""Comprehensive unit tests for astra-lint (AS001-AS012, TOML, CLI, formats, fix, init)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from astralint.analyzer import analyze_workspace
from astralint.cli import main
from astralint.fixer import fix_workspace
from astralint.formatters import format_json, format_markdown, format_sarif, format_text
from astralint.scaffold import init_workspace
from astralint.toml_parser import TomlDecodeError, _fallback_loads, parse_toml


class TestTomlParser(unittest.TestCase):
    def test_parse_valid_toml_and_fallback(self) -> None:
        sample = """
# Astra config
model = "gpt-6.3-astra"
model_reasoning_effort = "medium"
approval_policy = "on-request"
sandbox_mode = "workspace-write"
max_retries = 3
enabled = true
tags = ["astra", "codex"]
"""
        parsed = parse_toml(sample)
        fallback = _fallback_loads(sample)
        self.assertEqual(parsed["model"], "gpt-6.3-astra")
        self.assertEqual(fallback["model"], "gpt-6.3-astra")
        self.assertEqual(fallback["max_retries"], 3)
        self.assertEqual(fallback["enabled"], True)
        self.assertEqual(fallback["tags"], ["astra", "codex"])

    def test_invalid_toml_raises(self) -> None:
        with self.assertRaises(TomlDecodeError):
            parse_toml('model = "unterminated')


class TestAstraLintRules(unittest.TestCase):
    def _write(self, root: Path, rel: str, content: str) -> None:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def test_as001_token_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            big = "# AGENTS.md\n\n- Run `pytest`.\n" + ("- Architecture rule detail for service boundary validation.\n" * 60)
            self._write(root, "AGENTS.md", big)
            report = analyze_workspace(root, max_tokens=200)
            ids = {f.rule_id for f in report.findings}
            self.assertIn("AS001", ids)

    def test_as002_dead_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "src/real.py", "x = 1\n")
            self._write(root, "AGENTS.md", "# AGENTS\n- Real: `src/real.py`\n- Missing: `src/ghost.py`\n- Run `pytest`.\n")
            report = analyze_workspace(root)
            as002 = [f for f in report.findings if f.rule_id == "AS002"]
            self.assertEqual(len(as002), 1)
            self.assertIn("src/ghost.py", as002[0].message)

    def test_as003_undefined_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "package.json", '{"scripts": {"test": "vitest"}}\n')
            self._write(root, "Makefile", "build:\n\techo ok\n")
            self._write(
                root,
                "AGENTS.md",
                "# AGENTS\n- Run `npm run test` and `npm run missing_script`.\n- Run `make build` and `make nope`.\n",
            )
            report = analyze_workspace(root)
            as003 = [f for f in report.findings if f.rule_id == "AS003"]
            self.assertEqual(len(as003), 2)

    def test_as004_cross_file_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "AGENTS.md", "# AGENTS\n- Always use pnpm.\n- Run `pytest`.\n")
            self._write(root, "CLAUDE.md", "# CLAUDE\n- Always use npm.\n")
            report = analyze_workspace(root)
            as004 = [f for f in report.findings if f.rule_id == "AS004"]
            self.assertEqual(len(as004), 1)

    def test_as005_duplicates_and_as006_fillers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(
                root,
                "AGENTS.md",
                "# AGENTS\n"
                "- Always be helpful.\n"
                "- Never push directly to main.\n"
                "- Never push directly to main.\n"
                "- Run `pytest`.\n",
            )
            report = analyze_workspace(root)
            ids = [f.rule_id for f in report.findings]
            self.assertIn("AS005", ids)
            self.assertIn("AS006", ids)

    def test_as007_skill_frontmatter_and_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "AGENTS.md", "# AGENTS\n- Run `pytest`.\n")
            self._write(root, "skills/bad/SKILL.md", "# No Frontmatter\nDo things.\n")
            self._write(
                root,
                "skills/huge/SKILL.md",
                "---\nname: huge\ndescription: Huge skill\n---\n" + ("word " * 900),
            )
            report = analyze_workspace(root)
            as007 = [f for f in report.findings if f.rule_id == "AS007"]
            self.assertEqual(len(as007), 2)

    def test_as008_codex_config_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "AGENTS.md", "# AGENTS\n- Run `pytest`.\n")
            self._write(
                root,
                ".codex/config.toml",
                'model = "gpt-4o"\n'
                'model_reasoning_effort = "turbo"\n'
                'approval_policy = "never"\n'
                'sandbox_mode = "danger-full-access"\n',
            )
            report = analyze_workspace(root)
            as008 = [f for f in report.findings if f.rule_id == "AS008"]
            self.assertGreaterEqual(len(as008), 3)

    def test_as009_missing_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "AGENTS.md", "# AGENTS\n- Keep modules decoupled.\n")
            report = analyze_workspace(root)
            self.assertIn("AS009", {f.rule_id for f in report.findings})

    def test_as010_hardcoded_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_key = "sk-proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2"
            self._write(root, "AGENTS.md", f"# AGENTS\n- Run `pytest`.\n- Key: {fake_key}\n")
            report = analyze_workspace(root)
            self.assertIn("AS010", {f.rule_id for f in report.findings})

    def test_as011_monolithic_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sections = "\n".join(f"## Section {i}\n- Rule {i}.\n" for i in range(1, 8))
            self._write(root, "AGENTS.md", "# AGENTS\n- Run `pytest`.\n" + sections)
            report = analyze_workspace(root)
            self.assertIn("AS011", {f.rule_id for f in report.findings})

    def test_as012_broken_markdown_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write(root, "AGENTS.md", "# AGENTS\n- Run `pytest`.\n- See [guide](docs/nope.md).\n")
            report = analyze_workspace(root)
            self.assertIn("AS012", {f.rule_id for f in report.findings})


class TestFixInitAndCLI(unittest.TestCase):
    def test_fix_dry_run_and_apply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agents = root / "AGENTS.md"
            original = (
                "# AGENTS.md\n\n"
                "- Always be helpful.\n"
                "- Write clean code.\n"
                "- Never push to main.\n"
                "- Never push to main.\n\n\n"
                "- Run `pytest`.\n"
            )
            agents.write_text(original, encoding="utf-8")

            dry = fix_workspace(root, apply=False)
            self.assertGreater(dry.tokens_saved, 0)
            self.assertEqual(agents.read_text(encoding="utf-8"), original)

            applied = fix_workspace(root, apply=True)
            self.assertGreater(applied.tokens_saved, 0)
            cleaned = agents.read_text(encoding="utf-8")
            self.assertNotIn("Always be helpful", cleaned)
            self.assertEqual(cleaned.count("Never push to main"), 1)

    def test_init_scaffolds_100_score_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res = init_workspace(root)
            self.assertEqual(len(res.created), 3)
            self.assertEqual(len(res.skipped), 0)

            res2 = init_workspace(root, force=False)
            self.assertEqual(len(res2.created), 0)
            self.assertEqual(len(res2.skipped), 3)

            report = analyze_workspace(root)
            self.assertEqual(report.score, 100)
            self.assertEqual(report.grade, "A")
            self.assertEqual(report.error_count, 0)
            self.assertEqual(report.warning_count, 0)

    def test_formatters_and_cli_exit_codes(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        clean_dir = repo_root / "examples" / "clean-astra-repo"
        bloated_dir = repo_root / "examples" / "bloated-astra-repo"

        clean_report = analyze_workspace(clean_dir)
        self.assertEqual(clean_report.score, 100)
        self.assertEqual(clean_report.grade, "A")

        self.assertIn("100/100 (A)", format_text(clean_report))
        self.assertEqual(json.loads(format_json(clean_report))["score"], 100)
        sarif = json.loads(format_sarif(clean_report))
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(len(sarif["runs"][0]["tool"]["driver"]["rules"]), 12)
        self.assertIn("## astra-lint Report", format_markdown(clean_report))

        buf = io.StringIO()
        with redirect_stdout(buf):
            code_clean = main(["check", str(clean_dir), "--strict"])
        self.assertEqual(code_clean, 0)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            code_bloated = main(["check", str(bloated_dir)])
        self.assertEqual(code_bloated, 1)


if __name__ == "__main__":
    unittest.main()
