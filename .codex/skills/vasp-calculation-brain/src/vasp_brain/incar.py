"""Conservative INCAR parser with explicit unsupported-syntax reporting."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ParseIssue:
    code: str
    line: int
    message: str
    severity: str = "warning"


@dataclass
class IncarParseResult:
    values: dict[str, Any] = field(default_factory=dict)
    raw_values: dict[str, str] = field(default_factory=dict)
    issues: list[ParseIssue] = field(default_factory=list)
    supported: bool = True

    @property
    def unsupported_syntax(self) -> bool:
        return any(issue.code == "unsupported_syntax" for issue in self.issues)

    def as_dict(self) -> dict[str, Any]:
        return {
            "values": self.values,
            "raw_values": self.raw_values,
            "issues": [issue.__dict__ for issue in self.issues],
            "supported": self.supported,
            "unsupported_syntax": self.unsupported_syntax,
        }


def strip_comment(text: str) -> str:
    quote_char = None
    escaped = False
    for index, char in enumerate(text):
        if char == "\\" and quote_char and not escaped:
            escaped = True
            continue
        if char in {"'", '"'} and not escaped:
            if quote_char == char:
                quote_char = None
            elif quote_char is None:
                quote_char = char
        if char in {"!", "#"} and quote_char is None:
            return text[:index]
        escaped = False
    return text


def split_semicolons(text: str) -> list[str]:
    parts: list[str] = []
    start = 0
    quote_char = None
    escaped = False
    for index, char in enumerate(text):
        if char == "\\" and quote_char and not escaped:
            escaped = True
            continue
        if char in {"'", '"'} and not escaped:
            if quote_char == char:
                quote_char = None
            elif quote_char is None:
                quote_char = char
        if char == ";" and quote_char is None:
            parts.append(text[start:index])
            start = index + 1
        escaped = False
    parts.append(text[start:])
    return parts


def _parse_scalar(value: str) -> Any:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        return text[1:-1]
    upper = text.upper()
    if upper in {".TRUE.", "TRUE", "T"}:
        return True
    if upper in {".FALSE.", "FALSE", "F"}:
        return False
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text)
    if re.fullmatch(r"[+-]?(?:\d+\.?(?:\d*)?|\.\d+)(?:[EeDd][+-]?\d+)?", text):
        return float(text.replace("D", "E").replace("d", "e"))
    return text


def parse_value(value: str) -> Any:
    text = value.strip()
    if not text:
        return ""
    if text.startswith("{") or text.endswith("}"):
        return text
    if "*" in text:
        expanded = []
        for token in text.replace(",", " ").split():
            match = re.fullmatch(r"(\d+)\*(.+)", token)
            if match:
                count = int(match.group(1))
                scalar = _parse_scalar(match.group(2))
                if count > 100000 or not isinstance(scalar, (int, float, bool)):
                    raise ValueError("unsupported or excessive repetition")
                expanded.extend([scalar] * count)
            elif "*" in token:
                raise ValueError("unsupported repetition expression")
            else:
                expanded.append(_parse_scalar(token))
            if len(expanded) > 100000:
                raise ValueError("expanded array exceeds parser limit")
        return expanded
    # Arrays such as MAGMOM and LDAUU are retained as typed lists.
    if any(char.isspace() for char in text) and not (text.startswith(('"', "'")) and text.endswith(('"', "'"))):
        tokens = text.replace(",", " ").split()
        if len(tokens) > 1:
            return [_parse_scalar(token) for token in tokens]
    return _parse_scalar(text)


def parse_incar_text(text: str, *, strict: bool = False) -> IncarParseResult:
    result = IncarParseResult()
    logical_lines: list[tuple[int, str]] = []
    pending: str | None = None
    pending_line = 0
    quote_char: str | None = None
    for line_number, raw in enumerate(text.splitlines(), 1):
        line = strip_comment(raw).strip()
        if not line:
            continue
        if pending is not None:
            pending += " " + line
            if quote_char and line.count(quote_char) % 2:
                logical_lines.append((pending_line, pending))
                pending, quote_char = None, None
            continue
        unmatched = None
        escaped = False
        for char in line:
            if char == "\\" and unmatched and not escaped:
                escaped = True
                continue
            if char in {'"', "'"} and not escaped:
                if unmatched == char:
                    unmatched = None
                elif unmatched is None:
                    unmatched = char
            escaped = False
        if unmatched:
            pending, pending_line, quote_char = line, line_number, unmatched
        else:
            logical_lines.append((line_number, line))
    if pending is not None:
        result.issues.append(ParseIssue("unterminated_quote", pending_line, "quoted value continued to end of file", "error"))
        result.supported = False
        logical_lines.append((pending_line, pending))

    assignment = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\s*=\s*(.*)$")
    for line_number, logical in logical_lines:
        for statement in split_semicolons(logical):
            statement = statement.strip()
            if not statement:
                continue
            if "{" in statement or "}" in statement:
                result.issues.append(ParseIssue("unsupported_syntax", line_number, "brace/nested INCAR syntax is preserved as raw text but not interpreted", "error"))
                result.supported = False
            match = assignment.match(statement)
            if not match:
                result.issues.append(ParseIssue("unsupported_syntax", line_number, "expected TAG = VALUE assignment", "error"))
                result.supported = False
                continue
            tag, raw_value = match.groups()
            key = tag.upper()
            result.raw_values[key] = raw_value.strip()
            try:
                result.values[key] = parse_value(raw_value)
            except ValueError as exc:
                result.values[key] = raw_value
                result.issues.append(ParseIssue("unsupported_syntax", line_number, str(exc), "error"))
                result.supported = False
    if strict and not result.supported:
        raise ValueError("unsupported INCAR syntax: " + "; ".join(issue.message for issue in result.issues))
    return result


def parse_incar_file(path: str | Path, *, strict: bool = False) -> IncarParseResult:
    source = Path(path)
    return parse_incar_text(source.read_text(encoding="utf-8", errors="replace"), strict=strict)


def truthy(value: Any) -> bool:
    return value is True or str(value).upper() in {"TRUE", ".TRUE.", "T", "1"}


def as_int(value: Any, default: int | None = None) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def as_float(value: Any, default: float | None = None) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
