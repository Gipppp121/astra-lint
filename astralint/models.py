"""Core data models for astra-lint."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    file: str
    line: int
    message: str
    suggestion: str = ""
    fixable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "file": self.file,
            "line": self.line,
            "message": self.message,
            "suggestion": self.suggestion,
            "fixable": self.fixable,
        }


@dataclass
class FileProfile:
    path: str
    kind: str  # "agents", "agents_override", "codex_md", "codex_config", "skill", "cross_agent"
    tokens: int
    lines: int
    startup_loaded: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "tokens": self.tokens,
            "lines": self.lines,
            "startup_loaded": self.startup_loaded,
        }


@dataclass
class AnalysisReport:
    root: str
    files: list[FileProfile] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    max_tokens: int = 2000

    @property
    def startup_tokens(self) -> int:
        return sum(f.tokens for f in self.files if f.startup_loaded)

    @property
    def total_tokens(self) -> int:
        return sum(f.tokens for f in self.files)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.WARNING)

    @property
    def score(self) -> int:
        raw = 100 - (self.error_count * 12) - (self.warning_count * 4)
        return max(0, min(100, raw))

    @property
    def grade(self) -> str:
        s = self.score
        if s >= 90:
            return "A"
        if s >= 80:
            return "B"
        if s >= 70:
            return "C"
        if s >= 60:
            return "D"
        return "F"

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "score": self.score,
            "grade": self.grade,
            "startup_tokens": self.startup_tokens,
            "total_tokens": self.total_tokens,
            "max_tokens": self.max_tokens,
            "errors": self.error_count,
            "warnings": self.warning_count,
            "files": [f.to_dict() for f in self.files],
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass
class FileFixResult:
    path: str
    tokens_before: int
    tokens_after: int
    removed_duplicates: int = 0
    removed_fillers: int = 0
    trimmed_blank_lines: int = 0
    applied: bool = False

    @property
    def tokens_saved(self) -> int:
        return max(0, self.tokens_before - self.tokens_after)


@dataclass
class FixSummary:
    root: str
    applied: bool
    files: list[FileFixResult] = field(default_factory=list)

    @property
    def tokens_before(self) -> int:
        return sum(f.tokens_before for f in self.files)

    @property
    def tokens_after(self) -> int:
        return sum(f.tokens_after for f in self.files)

    @property
    def tokens_saved(self) -> int:
        return max(0, self.tokens_before - self.tokens_after)

    @property
    def percent_saved(self) -> float:
        if self.tokens_before == 0:
            return 0.0
        return round((self.tokens_saved / self.tokens_before) * 100.0, 1)
