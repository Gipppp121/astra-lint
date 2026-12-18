"""12 static analysis rules (AS001-AS012) for GPT-6.3 Astra workspaces."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .discovery import DiscoveredFile
from .models import FileProfile, Finding, Severity
from .tokenizer import estimate_tokens
from .toml_parser import TomlDecodeError, parse_toml

RULE_META: dict[str, tuple[str, str]] = {
    "AS001": ("Startup token budget", "Astra startup instruction files exceed recommended token budget."),
    "AS002": ("Dead path reference", "Referenced file or directory path does not exist in the repository."),
    "AS003": ("Undefined script command", "Referenced npm/Makefile/pyproject script is not defined."),
    "AS004": ("Cross-file instruction conflict", "Contradictory directives across agent instruction files."),
    "AS005": ("Duplicate directive", "Repeated instruction bullet wastes Astra context tokens."),
    "AS006": ("Zero-signal filler bullet", "Generic filler rule wastes Astra input and reasoning tokens."),
    "AS007": ("Invalid SKILL.md structure", "SKILL.md missing required frontmatter or exceeds progressive-disclosure size."),
    "AS008": ("Invalid .codex/config.toml", "Invalid or unsafe GPT-6.3 Astra setting in .codex/config.toml."),
    "AS009": ("Missing verification command", "Root AGENTS.md lacks a declared test/lint/build check command."),
    "AS010": ("Hardcoded secret", "Potential API key, token, or private key committed in agent config."),
    "AS011": ("Unscoped monolithic AGENTS.md", "Root AGENTS.md contains too many domain sections; split into nested AGENTS.md or SKILL.md."),
    "AS012": ("Broken local Markdown link", "Relative Markdown link target does not exist."),
}

FILLER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^(always\s+)?be\s+(helpful|concise|accurate|clear|polite|thorough|careful|proactive)\b", re.I),
    re.compile(r"^(always\s+)?write\s+(clean|good|maintainable|readable|modular|idiomatic|high[- ]quality)\s+code\b", re.I),
    re.compile(r"^(always\s+)?think\s+(carefully|step[- ]by[- ]step|before\s+acting|deeply)\b", re.I),
    re.compile(r"^(always\s+)?follow\s+(best\s+practices|industry\s+standards|coding\s+standards)\b", re.I),
    re.compile(r"^(always\s+)?(double[- ]check|verify)\s+your\s+(work|answers?|output)\b", re.I),
    re.compile(r"^do\s+not\s+(hallucinate|make\s+mistakes|break\s+things|introduce\s+bugs)\b", re.I),
    re.compile(r"^never\s+(hallucinate|guess|make\s+assumptions)\b", re.I),
    re.compile(r"^(always\s+)?end\s+with\s+a\s+summary(\s+and\s+next\s+steps)?\b", re.I),
    re.compile(r"^(always\s+)?explain\s+your\s+(reasoning|thought\s+process)\b", re.I),
    re.compile(r"^keep\s+code\s+(clean|simple|dry|maintainable)\b", re.I),
    re.compile(r"^strive\s+for\s+(excellence|clarity|simplicity)\b", re.I),
]

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI API key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("Hardcoded API key assignment", re.compile(r"(?i)\b(?:openai_api_key|api_key|secret_key|access_token)\s*[:=]\s*[\"'][A-Za-z0-9_\-\.]{16,}[\"']")),
]

VALID_REASONING_EFFORTS = {"low", "medium", "high", "xhigh"}
VALID_APPROVAL_POLICIES = {"untrusted", "on-failure", "on-request", "never"}
VALID_SANDBOX_MODES = {"read-only", "workspace-write", "danger-full-access"}

KNOWN_PATH_EXTS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".toml", ".yaml", ".yml",
    ".md", ".sh", ".bash", ".go", ".rs", ".java", ".rb", ".php", ".sql", ".css", ".scss",
    ".html", ".env", ".txt", ".cfg", ".ini", ".lock", ".dockerfile",
}

PATH_PREFIXES = (
    "src/", "app/", "lib/", "pkg/", "cmd/", "tests/", "test/", "scripts/", "config/",
    "docs/", "skills/", ".codex/", ".github/", "packages/", "services/", "api/", "web/",
)

CONFLICT_AXES: list[tuple[str, dict[str, re.Pattern[str]]]] = [
    (
        "package-manager",
        {
            "pnpm": re.compile(r"\b(?:use|prefer|run|always\s+use)\s+pnpm\b", re.I),
            "npm": re.compile(r"\b(?:use|prefer|run|always\s+use)\s+npm\b", re.I),
            "yarn": re.compile(r"\b(?:use|prefer|run|always\s+use)\s+yarn\b", re.I),
            "bun": re.compile(r"\b(?:use|prefer|run|always\s+use)\s+bun\b", re.I),
        },
    ),
    (
        "commit-confirmation",
        {
            "require-confirmation": re.compile(r"\b(?:never|do\s+not|don't)\s+(?:commit|push)\s+(?:without|before)\s+(?:explicit\s+)?(?:user\s+)?(?:confirmation|approval|asking)\b|\bask\s+(?:for\s+)?confirmation\s+before\s+(?:committing|pushing)\b", re.I),
            "auto-commit": re.compile(r"\b(?:commit|push)\s+(?:changes\s+)?(?:automatically|directly)\b|\bauto[- ]commit\b", re.I),
        },
    ),
    (
        "semicolons",
        {
            "use-semicolons": re.compile(r"\b(?:always\s+use|require)\s+semicolons\b", re.I),
            "no-semicolons": re.compile(r"\b(?:no|never\s+use|omit)\s+semicolons\b", re.I),
        },
    ),
    (
        "main-branch",
        {
            "protect-main": re.compile(r"\b(?:never|do\s+not|don't)\s+push\s+(?:directly\s+)?to\s+main\b", re.I),
            "direct-main": re.compile(r"\bpush\s+directly\s+to\s+main\b", re.I),
        },
    ),
]


def is_filler_bullet(line: str) -> bool:
    """Return True if a Markdown bullet line is a zero-signal filler rule (AS006)."""
    m = re.match(r"^\s*[-*+]\s+(.+)$", line)
    if not m:
        return False
    body = m.group(1).strip().rstrip(".!")
    if len(body) > 95:
        return False
    if "`" in body or "/" in body:
        return False
    return any(pat.search(body) for pat in FILLER_PATTERNS)


def normalize_directive(line: str) -> str | None:
    """Normalize a Markdown bullet directive for duplicate detection (AS005)."""
    m = re.match(r"^\s*[-*+]\s+(.+)$", line)
    if not m:
        return None
    body = m.group(1).strip().lower()
    body = re.sub(r"[`*_~]", "", body)
    body = re.sub(r"[^a-z0-9\s/.-]", "", body)
    body = re.sub(r"\s+", " ", body).strip()
    if len(body) < 12:
        return None
    return body


def _iter_non_code_lines(text: str) -> list[tuple[int, str]]:
    """Return (1-based line_no, line) excluding fenced code blocks."""
    out: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((idx, line))
    return out


def check_as001_token_budget(
    profiles: list[FileProfile], max_tokens: int
) -> list[Finding]:
    """AS001: Startup token budget / bloat check on Astra instruction files."""
    findings: list[Finding] = []
    startup_files = [p for p in profiles if p.startup_loaded and p.kind in ("agents", "agents_override", "codex_md")]
    per_file_limit = min(1500, max_tokens)

    for prof in startup_files:
        if prof.tokens > per_file_limit:
            findings.append(
                Finding(
                    rule_id="AS001",
                    severity=Severity.WARNING,
                    file=prof.path,
                    line=1,
                    message=f"Startup file uses {prof.tokens} tokens (per-file target <= {per_file_limit} tok)",
                    suggestion="Trim generic rules and move domain runbooks into nested AGENTS.md or on-demand SKILL.md files.",
                )
            )

    total_startup = sum(p.tokens for p in profiles if p.startup_loaded)
    if total_startup > max_tokens:
        anchor = startup_files[0].path if startup_files else (profiles[0].path if profiles else "AGENTS.md")
        findings.append(
            Finding(
                rule_id="AS001",
                severity=Severity.ERROR,
                file=anchor,
                line=1,
                message=f"Total startup context is {total_startup} tokens, exceeding --max-tokens budget ({max_tokens})",
                suggestion="Reduce startup instructions or offload specialized workflows to SKILL.md.",
            )
        )
    return findings


def _looks_like_repo_path(token: str) -> bool:
    if not token or len(token) > 120:
        return False
    if any(ch in token for ch in ("*", "?", "<", ">", "{", "}", "$", " ", "|", ":", "@")):
        return False
    if token.startswith(("http://", "https://", "mailto:", "/", "~", "-")):
        return False
    if token in (".", "..", "e.g.", "i.e."):
        return False
    if "/" in token:
        if token.startswith(PATH_PREFIXES):
            return True
        suffix = Path(token).suffix.lower()
        if suffix in KNOWN_PATH_EXTS:
            return True
        return False
    return False


def check_as002_dead_paths(
    root: Path, files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS002: Dead file/directory path references inside Astra markdown files."""
    findings: list[Finding] = []
    backtick_re = re.compile(r"`([^`\n]+)`")

    for df in files:
        if df.kind not in ("agents", "agents_override", "codex_md", "skill"):
            continue
        text = contents.get(df.rel_path, "")
        seen: set[tuple[int, str]] = set()
        for line_no, line in _iter_non_code_lines(text):
            for match in backtick_re.finditer(line):
                raw = match.group(1).strip().rstrip(".,;:")
                if " " in raw:
                    continue
                candidate = raw.lstrip("./") if raw.startswith("./") else raw
                if not _looks_like_repo_path(candidate):
                    continue
                if (line_no, candidate) in seen:
                    continue
                seen.add((line_no, candidate))
                target_root = root / candidate
                target_rel = df.abs_path.parent / candidate
                if not target_root.exists() and not target_rel.exists():
                    findings.append(
                        Finding(
                            rule_id="AS002",
                            severity=Severity.ERROR,
                            file=df.rel_path,
                            line=line_no,
                            message=f"Referenced path '{candidate}' does not exist",
                            suggestion="Update or remove the stale path reference so Astra does not waste tool calls.",
                        )
                    )
    return findings


def _load_defined_scripts(root: Path) -> tuple[set[str] | None, set[str] | None, set[str] | None]:
    pkg_scripts: set[str] | None = None
    pkg_path = root / "package.json"
    if pkg_path.is_file():
        try:
            data = json.loads(pkg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("scripts"), dict):
                pkg_scripts = set(data["scripts"].keys())
            else:
                pkg_scripts = set()
        except Exception:
            pkg_scripts = None

    make_targets: set[str] | None = None
    make_path = root / "Makefile"
    if make_path.is_file():
        try:
            targets: set[str] = set()
            for line in make_path.read_text(encoding="utf-8").splitlines():
                m = re.match(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", line)
                if m and not m.group(1).startswith("."):
                    targets.add(m.group(1))
            make_targets = targets
        except Exception:
            make_targets = None

    py_scripts: set[str] | None = None
    py_path = root / "pyproject.toml"
    if py_path.is_file():
        try:
            pdata = parse_toml(py_path.read_text(encoding="utf-8"))
            scripts: set[str] = set()
            proj_scripts = pdata.get("project", {}).get("scripts", {})
            if isinstance(proj_scripts, dict):
                scripts.update(proj_scripts.keys())
            poetry_scripts = pdata.get("tool", {}).get("poetry", {}).get("scripts", {})
            if isinstance(poetry_scripts, dict):
                scripts.update(poetry_scripts.keys())
            py_scripts = scripts
        except Exception:
            py_scripts = None

    return pkg_scripts, make_targets, py_scripts


def check_as003_undefined_scripts(
    root: Path, files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS003: Undefined package.json / Makefile / pyproject.toml script commands."""
    pkg_scripts, make_targets, py_scripts = _load_defined_scripts(root)
    findings: list[Finding] = []

    npm_re = re.compile(r"\b(?:npm|pnpm|bun)\s+run\s+([A-Za-z0-9_:-]+)")
    yarn_re = re.compile(r"\byarn\s+(?:run\s+)?([A-Za-z0-9_:-]+)")
    make_re = re.compile(r"\bmake\s+([A-Za-z0-9_.-]+)")
    poetry_re = re.compile(r"\bpoetry\s+run\s+([A-Za-z0-9_.-]+)")

    yarn_builtins = {"install", "add", "remove", "upgrade", "init", "dlx", "workspaces", "cache", "info", "why"}
    py_common_tools = {"pytest", "python", "python3", "ruff", "mypy", "black", "flake8", "unittest"}

    for df in files:
        if df.kind not in ("agents", "agents_override", "codex_md", "skill"):
            continue
        text = contents.get(df.rel_path, "")
        for line_no, line in enumerate(text.splitlines(), start=1):
            if pkg_scripts is not None:
                for m in npm_re.finditer(line):
                    script = m.group(1)
                    if script not in pkg_scripts:
                        findings.append(
                            Finding(
                                rule_id="AS003",
                                severity=Severity.ERROR,
                                file=df.rel_path,
                                line=line_no,
                                message=f"Script '{script}' is not defined in package.json",
                                suggestion="Add the script to package.json or update the command in Astra instructions.",
                            )
                        )
                for m in yarn_re.finditer(line):
                    script = m.group(1)
                    if script not in yarn_builtins and script not in pkg_scripts:
                        findings.append(
                            Finding(
                                rule_id="AS003",
                                severity=Severity.ERROR,
                                file=df.rel_path,
                                line=line_no,
                                message=f"Script '{script}' is not defined in package.json",
                                suggestion="Add the script to package.json or update the yarn command.",
                            )
                        )

            if make_targets is not None:
                for m in make_re.finditer(line):
                    target = m.group(1)
                    if target.startswith("-"):
                        continue
                    if target not in make_targets:
                        findings.append(
                            Finding(
                                rule_id="AS003",
                                severity=Severity.ERROR,
                                file=df.rel_path,
                                line=line_no,
                                message=f"Target '{target}' is not defined in Makefile",
                                suggestion="Define the target in Makefile or fix the reference.",
                            )
                        )

            if py_scripts is not None and py_scripts:
                for m in poetry_re.finditer(line):
                    script = m.group(1)
                    if script not in py_common_tools and script not in py_scripts:
                        findings.append(
                            Finding(
                                rule_id="AS003",
                                severity=Severity.ERROR,
                                file=df.rel_path,
                                line=line_no,
                                message=f"Script '{script}' is not defined in pyproject.toml",
                                suggestion="Define the script under [project.scripts] or [tool.poetry.scripts].",
                            )
                        )
    return findings


def check_as004_conflicts(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS004: Cross-file instruction conflicts across Astra and adjacent agent files."""
    findings: list[Finding] = []
    recorded: dict[str, dict[str, tuple[str, int]]] = {axis: {} for axis, _ in CONFLICT_AXES}

    relevant = [f for f in files if f.kind in ("agents", "agents_override", "codex_md", "cross_agent")]
    for df in relevant:
        text = contents.get(df.rel_path, "")
        for line_no, line in _iter_non_code_lines(text):
            for axis, variants in CONFLICT_AXES:
                for variant_name, pattern in variants.items():
                    if pattern.search(line):
                        existing = recorded[axis]
                        for other_variant, (other_file, other_line) in existing.items():
                            if other_variant != variant_name and other_file != df.rel_path:
                                findings.append(
                                    Finding(
                                        rule_id="AS004",
                                        severity=Severity.ERROR,
                                        file=df.rel_path,
                                        line=line_no,
                                        message=(
                                            f"Cross-file conflict with {other_file}:{other_line} "
                                            f"({axis}: '{variant_name}' vs '{other_variant}')"
                                        ),
                                        suggestion="Reconcile conflicting directives so Astra and other tools follow one source of truth.",
                                    )
                                )
                        if variant_name not in existing:
                            existing[variant_name] = (df.rel_path, line_no)
    return findings


def check_as005_duplicates(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS005: Duplicate directives within or across Astra instruction files (fixable)."""
    findings: list[Finding] = []
    seen: dict[str, tuple[str, int]] = {}

    for df in files:
        if df.kind not in ("agents", "agents_override", "codex_md"):
            continue
        text = contents.get(df.rel_path, "")
        for line_no, line in _iter_non_code_lines(text):
            norm = normalize_directive(line)
            if not norm:
                continue
            if norm in seen:
                orig_file, orig_line = seen[norm]
                loc = f"line {orig_line}" if orig_file == df.rel_path else f"{orig_file}:{orig_line}"
                findings.append(
                    Finding(
                        rule_id="AS005",
                        severity=Severity.WARNING,
                        file=df.rel_path,
                        line=line_no,
                        message=f"Duplicate directive already declared at {loc}",
                        suggestion="Run 'astra-lint fix --apply' to deduplicate.",
                        fixable=True,
                    )
                )
            else:
                seen[norm] = (df.rel_path, line_no)
    return findings


def check_as006_fillers(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS006: Zero-signal filler bullets that waste Astra reasoning/input tokens (fixable)."""
    findings: list[Finding] = []
    for df in files:
        if df.kind not in ("agents", "agents_override", "codex_md", "skill"):
            continue
        text = contents.get(df.rel_path, "")
        for line_no, line in _iter_non_code_lines(text):
            if is_filler_bullet(line):
                snippet = line.strip().lstrip("-*+ ").strip()
                findings.append(
                    Finding(
                        rule_id="AS006",
                        severity=Severity.WARNING,
                        file=df.rel_path,
                        line=line_no,
                        message=f"Zero-signal filler bullet: '{snippet}'",
                        suggestion="Delete generic filler rules ('delete before you add' for GPT-6.3 Astra) or run 'astra-lint fix --apply'.",
                        fixable=True,
                    )
                )
    return findings


def check_as007_skills(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS007: SKILL.md frontmatter validation and progressive-disclosure body size check."""
    findings: list[Finding] = []
    for df in files:
        if df.kind != "skill":
            continue
        text = contents.get(df.rel_path, "")
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            findings.append(
                Finding(
                    rule_id="AS007",
                    severity=Severity.ERROR,
                    file=df.rel_path,
                    line=1,
                    message="SKILL.md is missing YAML frontmatter (required: name, description)",
                    suggestion="Add YAML frontmatter with 'name' and 'description' at the top of SKILL.md.",
                )
            )
            continue

        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break

        if end_idx is None:
            findings.append(
                Finding(
                    rule_id="AS007",
                    severity=Severity.ERROR,
                    file=df.rel_path,
                    line=1,
                    message="SKILL.md frontmatter is not closed with '---'",
                    suggestion="Close the YAML frontmatter block with '---'.",
                )
            )
            continue

        fm_lines = lines[1:end_idx]
        fm_keys: dict[str, str] = {}
        for fml in fm_lines:
            if ":" in fml:
                k, v = fml.split(":", 1)
                fm_keys[k.strip()] = v.strip().strip("\"'")

        if not fm_keys.get("name"):
            findings.append(
                Finding(
                    rule_id="AS007",
                    severity=Severity.ERROR,
                    file=df.rel_path,
                    line=2,
                    message="SKILL.md frontmatter missing required 'name' field",
                    suggestion="Add 'name: <skill-name>' to frontmatter.",
                )
            )
        if not fm_keys.get("description"):
            findings.append(
                Finding(
                    rule_id="AS007",
                    severity=Severity.ERROR,
                    file=df.rel_path,
                    line=2,
                    message="SKILL.md frontmatter missing required 'description' field",
                    suggestion="Add a concise 'description' so Astra knows when to load this skill.",
                )
            )

        body = "\n".join(lines[end_idx + 1 :])
        body_tokens = estimate_tokens(body)
        if body_tokens > 800:
            findings.append(
                Finding(
                    rule_id="AS007",
                    severity=Severity.WARNING,
                    file=df.rel_path,
                    line=end_idx + 2,
                    message=f"SKILL.md body is {body_tokens} tokens (recommended <= 800 for progressive disclosure)",
                    suggestion="Move reference tables or scripts into separate files inside the skill folder.",
                )
            )
    return findings


def _find_toml_key_line(text: str, key: str) -> int:
    pat = re.compile(rf"^\s*{re.escape(key)}\s*=")
    for idx, line in enumerate(text.splitlines(), start=1):
        if pat.match(line):
            return idx
    return 1


def check_as008_codex_config(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS008: .codex/config.toml Astra configuration validation."""
    findings: list[Finding] = []
    for df in files:
        if df.kind != "codex_config":
            continue
        text = contents.get(df.rel_path, "")
        try:
            data = parse_toml(text)
        except TomlDecodeError as exc:
            findings.append(
                Finding(
                    rule_id="AS008",
                    severity=Severity.ERROR,
                    file=df.rel_path,
                    line=exc.line,
                    message=f"Invalid TOML syntax in {df.rel_path}: {exc}",
                    suggestion="Fix TOML syntax so Codex CLI can load your Astra configuration.",
                )
            )
            continue

        model = data.get("model")
        if not isinstance(model, str) or not model.strip():
            findings.append(
                Finding(
                    rule_id="AS008",
                    severity=Severity.WARNING,
                    file=df.rel_path,
                    line=1,
                    message="Missing 'model' setting in .codex/config.toml",
                    suggestion='Set model = "gpt-6.3-astra" explicitly for reproducible runs.',
                )
            )
        elif "astra" not in model.lower() and not model.lower().startswith("gpt-6.3"):
            findings.append(
                Finding(
                    rule_id="AS008",
                    severity=Severity.WARNING,
                    file=df.rel_path,
                    line=_find_toml_key_line(text, "model"),
                    message=f"Model '{model}' is not GPT-6.3 Astra",
                    suggestion='Use model = "gpt-6.3-astra" for GPT-6.3 Astra workspaces.',
                )
            )

        effort = data.get("model_reasoning_effort")
        if effort is not None:
            if not isinstance(effort, str) or effort not in VALID_REASONING_EFFORTS:
                findings.append(
                    Finding(
                        rule_id="AS008",
                        severity=Severity.ERROR,
                        file=df.rel_path,
                        line=_find_toml_key_line(text, "model_reasoning_effort"),
                        message=(
                            f"Invalid model_reasoning_effort '{effort}' "
                            f"(expected one of: low, medium, high, xhigh)"
                        ),
                        suggestion='Set model_reasoning_effort = "medium" (recommended default for GPT-6.3 Astra).',
                    )
                )

        approval = data.get("approval_policy")
        if approval is not None:
            if not isinstance(approval, str) or approval not in VALID_APPROVAL_POLICIES:
                findings.append(
                    Finding(
                        rule_id="AS008",
                        severity=Severity.ERROR,
                        file=df.rel_path,
                        line=_find_toml_key_line(text, "approval_policy"),
                        message=(
                            f"Invalid approval_policy '{approval}' "
                            f"(expected one of: untrusted, on-failure, on-request, never)"
                        ),
                        suggestion='Set approval_policy = "on-request" or "on-failure".',
                    )
                )

        sandbox = data.get("sandbox_mode")
        if sandbox is not None:
            if not isinstance(sandbox, str) or sandbox not in VALID_SANDBOX_MODES:
                findings.append(
                    Finding(
                        rule_id="AS008",
                        severity=Severity.ERROR,
                        file=df.rel_path,
                        line=_find_toml_key_line(text, "sandbox_mode"),
                        message=(
                            f"Invalid sandbox_mode '{sandbox}' "
                            f"(expected one of: read-only, workspace-write, danger-full-access)"
                        ),
                        suggestion='Set sandbox_mode = "workspace-write" for safe local editing.',
                    )
                )

        if sandbox == "danger-full-access" and approval == "never":
            findings.append(
                Finding(
                    rule_id="AS008",
                    severity=Severity.ERROR,
                    file=df.rel_path,
                    line=_find_toml_key_line(text, "sandbox_mode"),
                    message="Unsafe combination: sandbox_mode='danger-full-access' with approval_policy='never'",
                    suggestion='Use sandbox_mode = "workspace-write" or require approval_policy = "on-request".',
                )
            )
    return findings


def check_as009_verification_command(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS009: Root AGENTS.md must declare a verification/test/lint command."""
    findings: list[Finding] = []
    verify_re = re.compile(
        r"\b(?:pytest|unittest|jest|vitest|cargo\s+test|go\s+test|npm\s+(?:run\s+)?(?:test|lint|check|typecheck|build)|"
        r"pnpm\s+(?:run\s+)?(?:test|lint|check|typecheck|build)|yarn\s+(?:test|lint|check|build)|"
        r"bun\s+(?:test|run\s+(?:test|lint|check))|make\s+(?:test|check|lint)|ruff\s+check|mypy|tsc\s+--noEmit)\b",
        re.I,
    )
    for df in files:
        if df.rel_path != "AGENTS.md":
            continue
        text = contents.get(df.rel_path, "")
        if not verify_re.search(text):
            findings.append(
                Finding(
                    rule_id="AS009",
                    severity=Severity.WARNING,
                    file=df.rel_path,
                    line=1,
                    message="Root AGENTS.md does not declare a verification/test command",
                    suggestion="Add a concrete test, lint, or typecheck command so Astra autonomous loops can verify edits.",
                )
            )
    return findings


def check_as010_secrets(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS010: Hardcoded secrets / API keys / tokens in Astra config files."""
    findings: list[Finding] = []
    for df in files:
        if df.kind not in ("agents", "agents_override", "codex_md", "codex_config", "skill"):
            continue
        text = contents.get(df.rel_path, "")
        for line_no, line in enumerate(text.splitlines(), start=1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(
                        Finding(
                            rule_id="AS010",
                            severity=Severity.ERROR,
                            file=df.rel_path,
                            line=line_no,
                            message=f"Potential hardcoded secret detected ({label})",
                            suggestion="Remove the credential and reference an environment variable instead.",
                        )
                    )
                    break
    return findings


def check_as011_monolithic_root(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS011: Unscoped monolithic rules in root AGENTS.md."""
    findings: list[Finding] = []
    for df in files:
        if df.rel_path != "AGENTS.md":
            continue
        text = contents.get(df.rel_path, "")
        lines = text.splitlines()
        headings = [
            (idx, line.strip())
            for idx, line in _iter_non_code_lines(text)
            if re.match(r"^#{2,3}\s+\S", line)
        ]
        if len(headings) >= 6 or len(lines) > 120:
            findings.append(
                Finding(
                    rule_id="AS011",
                    severity=Severity.WARNING,
                    file=df.rel_path,
                    line=headings[5][0] if len(headings) >= 6 else 121,
                    message=(
                        f"Root AGENTS.md is monolithic ({len(headings)} sections, {len(lines)} lines)"
                    ),
                    suggestion="Move subdirectory rules to scoped nested AGENTS.md files and specialized workflows to skills/*/SKILL.md.",
                )
            )
    return findings


def check_as012_broken_links(
    files: list[DiscoveredFile], contents: dict[str, str]
) -> list[Finding]:
    """AS012: Broken local Markdown links in AGENTS.md / SKILL.md."""
    findings: list[Finding] = []
    link_re = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

    for df in files:
        if df.kind not in ("agents", "agents_override", "codex_md", "skill"):
            continue
        text = contents.get(df.rel_path, "")
        for line_no, line in _iter_non_code_lines(text):
            for m in link_re.finditer(line):
                target = m.group(1).strip()
                if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                    continue
                clean_target = target.split("#", 1)[0].split("?", 1)[0]
                if not clean_target:
                    continue
                resolved = (df.abs_path.parent / clean_target).resolve()
                if not resolved.exists():
                    findings.append(
                        Finding(
                            rule_id="AS012",
                            severity=Severity.ERROR,
                            file=df.rel_path,
                            line=line_no,
                            message=f"Broken local Markdown link target '{target}'",
                            suggestion="Fix the relative link path or remove the dead reference.",
                        )
                    )
    return findings
