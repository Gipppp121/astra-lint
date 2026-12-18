![astra-lint cover](assets/cover.png)

# astra-lint

[![Follow @gippp69 on X](https://img.shields.io/badge/Follow-@gippp69-101216?style=flat-square&logo=x&logoColor=white)](https://x.com/gippp69) [![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-101216?style=flat-square)](https://www.python.org/) [![License: MIT](https://img.shields.io/badge/license-MIT-101216?style=flat-square)](LICENSE)

Follow [@gippp69](https://x.com/gippp69) on X for GPT-6.3 Astra workflows and developer tooling.

**Static analyzer, startup token profiler, and auto-fixer for GPT-6.3 Astra workspaces.** Zero third-party dependencies. Built for `AGENTS.md`, `AGENTS.override.md`, `CODEX.md`, `.codex/config.toml`, and `SKILL.md`.

---

## Why astra-lint

Most repositories migrating to **GPT-6.3 Astra** (`gpt-6.3-astra`) carry over bloated rule files written for weaker models: generic filler bullets, stale file paths, undefined npm or Make scripts, broken local links, and contradictory instructions across `AGENTS.md` and `CLAUDE.md`.

OpenAI's GPT-6.3 Astra guidance is direct: **delete before you add**, keep startup instructions lean and cache-friendly, run `model_reasoning_effort = "medium"` as the baseline, and push specialized workflows into on-demand `SKILL.md` files. `astra-lint` enforces those constraints deterministically in your terminal and CI.

## Quickstart

Requires Python 3.10+. No external dependencies.

```bash
git clone https://github.com/Gipppp121/astra-lint.git
cd astra-lint
pip install -e .
```

Or run directly without installing:

```bash
python3 -m astralint check .
```

## Commands

### 1. Check a workspace

```bash
astra-lint check examples/bloated-astra-repo
```

Verified output on `examples/bloated-astra-repo`:

```text
astra-lint v0.1.0  |  Score 0/100 (F)  |  Startup 239 tok  |  Issues 8 err / 6 warn

CONTEXT PROFILE
  AGENTS.md                193 tok  (10%)  [startup]
  .codex/config.toml        46 tok  ( 2%)  [startup]
  CLAUDE.md                 32 tok  ( 2%)  [on-demand]
  skills/deploy/SKILL.md    30 tok  ( 2%)  [on-demand]

DIAGNOSTICS (14)
  ERR  AS008  .codex/config.toml:2  Invalid model_reasoning_effort 'ultra' (expected one of: low, medium, high, xhigh)
  ERR  AS008  .codex/config.toml:4  Unsafe combination: sandbox_mode='danger-full-access' with approval_policy='never'
  ERR  AS002  AGENTS.md:11  Referenced path 'src/legacy_auth.ts' does not exist
  ERR  AS003  AGENTS.md:17  Script 'lint:legacy' is not defined in package.json
  ERR  AS012  AGENTS.md:18  Broken local Markdown link target 'docs/missing_runbook.md'
  ERR  AS004  CLAUDE.md:3  Cross-file conflict with AGENTS.md:12 (package-manager: 'npm' vs 'pnpm')
  ERR  AS004  CLAUDE.md:4  Cross-file conflict with AGENTS.md:13 (commit-confirmation: 'auto-commit' vs 'require-confirmation')
  ERR  AS007  skills/deploy/SKILL.md:1  SKILL.md is missing YAML frontmatter (required: name, description)
  WRN  AS006  AGENTS.md:4  Zero-signal filler bullet: 'Always be helpful and concise.' [fixable]
  WRN  AS006  AGENTS.md:5  Zero-signal filler bullet: 'Always write clean code and follow best practices.' [fixable]
  WRN  AS006  AGENTS.md:6  Zero-signal filler bullet: 'Think step by step before acting.' [fixable]
  WRN  AS006  AGENTS.md:7  Zero-signal filler bullet: 'Always end with a summary and next steps.' [fixable]
  WRN  AS005  AGENTS.md:14  Duplicate directive already declared at line 13 [fixable]
  WRN  AS006  skills/deploy/SKILL.md:3  Zero-signal filler bullet: 'Always double-check your work.' [fixable]
```

Flags:
- `--format text|json|sarif|markdown` — select output format (default: `text`)
- `--max-tokens N` — startup context token budget (default: `2000`)
- `--strict` — exit non-zero on warnings as well as errors

### 2. Auto-fix duplicates and filler bullets

Dry-run by default; pass `--apply` to write changes in place.

```bash
astra-lint fix examples/bloated-astra-repo
```

Verified output:

```text
astra-lint fix (DRY-RUN)
  AGENTS.md: 193 -> 129 tok (saved 64 tok; -1 dup, -4 filler, -0 blank)
  skills/deploy/SKILL.md: 30 -> 19 tok (saved 11 tok; -0 dup, -1 filler, -0 blank)
Total: 223 -> 148 tok (saved 75 tok, -33.6%)
Re-run with --apply to write changes.
```

### 3. Scaffold a clean 100/100 Astra starter

Creates `AGENTS.md`, `.codex/config.toml` (`gpt-6.3-astra`, `medium` effort, `workspace-write`), and `skills/verify/SKILL.md` without overwriting existing files unless `--force` is passed.

```bash
astra-lint init .
astra-lint check . --strict
```

## Rules (`AS001`–`AS012`)

| Rule | Severity | Auto-fix | What it checks |
| --- | --- | :---: | --- |
| `AS001` | Error / Warn | No | Startup token budget and bloat on `AGENTS.md`, `AGENTS.override.md`, `CODEX.md` |
| `AS002` | Error | No | Dead file and directory path references in Astra Markdown files |
| `AS003` | Error | No | Undefined `package.json`, `Makefile`, or `pyproject.toml` script commands |
| `AS004` | Error | No | Cross-file instruction conflicts (`AGENTS.md` vs `AGENTS.override.md`, `CODEX.md`, `CLAUDE.md`, `.cursorrules`) |
| `AS005` | Warning | Yes | Duplicate directives within or across Astra instruction files |
| `AS006` | Warning | Yes | Zero-signal filler bullets ("be helpful", "write clean code", "think step by step") |
| `AS007` | Error / Warn | No | `SKILL.md` YAML frontmatter (`name`, `description`) and progressive-disclosure body size |
| `AS008` | Error / Warn | No | `.codex/config.toml` TOML syntax, `model`, `model_reasoning_effort`, `approval_policy`, and `sandbox_mode` |
| `AS009` | Warning | No | Missing verification/test/lint command in root `AGENTS.md` |
| `AS010` | Error | No | Hardcoded API keys, tokens, or private keys in Astra configs |
| `AS011` | Warning | No | Unscoped monolithic root `AGENTS.md` that should be split into nested `AGENTS.md` or `SKILL.md` |
| `AS012` | Error | No | Broken relative Markdown links in `AGENTS.md` and `SKILL.md` |

## GitHub Actions (SARIF)

```yaml
name: Astra Lint
on: [push, pull_request]

jobs:
  astra-lint:
    runs-on: ubuntu-latest
    permissions:
      security-events: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install git+https://github.com/Gipppp121/astra-lint.git
      - run: astra-lint check . --format sarif > astra-lint.sarif
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: astra-lint.sarif
```

## Development

```bash
python3 -m unittest discover -s tests -v
python3 -m astralint check examples/clean-astra-repo --strict
```

---

Built by [@gippp69](https://x.com/gippp69) · MIT License
