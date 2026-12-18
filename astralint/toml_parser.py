"""TOML parser using stdlib tomllib (Python 3.11+) with clean Python 3.10 fallback."""

from __future__ import annotations

import re
from typing import Any

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    tomllib = None  # type: ignore[assignment]


class TomlDecodeError(ValueError):
    """Raised when a TOML document cannot be parsed."""

    def __init__(self, message: str, line: int = 1) -> None:
        super().__init__(message)
        self.line = line


def _parse_scalar(raw: str, line_no: int) -> Any:
    val = raw.strip()
    if not val:
        raise TomlDecodeError("Empty value in TOML assignment", line_no)
    if (val.startswith('"') and val.endswith('"') and len(val) >= 2) or (
        val.startswith("'") and val.endswith("'") and len(val) >= 2
    ):
        return val[1:-1]
    if val == "true":
        return True
    if val == "false":
        return False
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item, line_no) for item in inner.split(",") if item.strip()]
    if re.fullmatch(r"[+-]?\d+", val):
        return int(val)
    if re.fullmatch(r"[+-]?\d+\.\d+", val):
        return float(val)
    raise TomlDecodeError(f"Unsupported or invalid TOML value: {val}", line_no)


def _fallback_loads(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    current = data
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        in_quote: str | None = None
        cleaned_chars: list[str] = []
        for ch in line:
            if ch in ('"', "'"):
                if in_quote is None:
                    in_quote = ch
                elif in_quote == ch:
                    in_quote = None
            if ch == "#" and in_quote is None:
                break
            cleaned_chars.append(ch)
        line = "".join(cleaned_chars).strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section_name = line[1:-1].strip()
            if not section_name:
                raise TomlDecodeError("Empty table header", idx)
            target = data
            for part in section_name.split("."):
                part = part.strip()
                if part not in target or not isinstance(target[part], dict):
                    target[part] = {}
                target = target[part]
            current = target
            continue
        if "=" not in line:
            raise TomlDecodeError(f"Expected '=' in TOML line: {line}", idx)
        key, val = line.split("=", 1)
        key = key.strip()
        if not key:
            raise TomlDecodeError("Empty key in TOML assignment", idx)
        current[key] = _parse_scalar(val, idx)
    return data


def parse_toml(text: str) -> dict[str, Any]:
    """Parse TOML text into a dictionary."""
    if tomllib is not None:
        try:
            return tomllib.loads(text)
        except Exception as exc:
            line = 1
            m = re.search(r"line\s+(\d+)", str(exc))
            if m:
                line = int(m.group(1))
            raise TomlDecodeError(str(exc), line=line) from exc
    return _fallback_loads(text)
