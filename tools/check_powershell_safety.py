import argparse
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    line: int
    column: int
    message: str


_FOREACH_HEADER = re.compile(r"\bforeach\s*\(", re.IGNORECASE)


def _mask_non_code(text: str) -> str:
    """Replace strings and comments with spaces while preserving line positions."""
    chars = list(text)
    length = len(text)
    index = 0

    def blank(start: int, end: int) -> None:
        for offset in range(start, min(end, length)):
            if chars[offset] not in "\r\n":
                chars[offset] = " "

    while index < length:
        if text.startswith("<#", index):
            end_marker = text.find("#>", index + 2)
            end = length if end_marker == -1 else end_marker + 2
            blank(index, end)
            index = end
            continue

        if text[index] == "#":
            end = text.find("\n", index)
            end = length if end == -1 else end
            blank(index, end)
            index = end
            continue

        if text.startswith("@'", index) or text.startswith('@"', index):
            quote = text[index + 1]
            if index + 2 < length and text[index + 2] in "\r\n":
                terminator = quote + "@"
                match = re.search(
                    rf"(?m)^[ \t]*{re.escape(terminator)}[ \t]*(?:\r?$)",
                    text[index + 2 :],
                )
                end = length if match is None else index + 2 + match.end()
                blank(index, end)
                index = end
                continue

        if text[index] in "'\"":
            quote = text[index]
            cursor = index + 1
            while cursor < length:
                if quote == "'" and text.startswith("''", cursor):
                    cursor += 2
                    continue
                if quote == '"' and text[cursor] == "`" and cursor + 1 < length:
                    cursor += 2
                    continue
                if text[cursor] == quote:
                    cursor += 1
                    break
                cursor += 1
            blank(index, cursor)
            index = cursor
            continue

        index += 1

    return "".join(chars)


def _matching_delimiter(text: str, start: int, opening: str, closing: str) -> int | None:
    depth = 0
    for index in range(start, len(text)):
        character = text[index]
        if character == opening:
            depth += 1
        elif character == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def _skip_space(text: str, start: int) -> int:
    index = start
    while index < len(text) and text[index].isspace():
        index += 1
    return index


def _line_column(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    line_start = text.rfind("\n", 0, offset) + 1
    return line, offset - line_start + 1


def find_invalid_foreach_pipelines(text: str) -> list[Finding]:
    """Find statement-form foreach blocks used directly as a pipeline source."""
    masked = _mask_non_code(text)
    findings: list[Finding] = []

    for match in _FOREACH_HEADER.finditer(masked):
        open_paren = masked.find("(", match.start(), match.end())
        close_paren = (
            _matching_delimiter(masked, open_paren, "(", ")") if open_paren != -1 else None
        )
        if close_paren is None:
            continue

        open_brace = _skip_space(masked, close_paren + 1)
        if open_brace >= len(masked) or masked[open_brace] != "{":
            continue
        close_brace = _matching_delimiter(masked, open_brace, "{", "}")
        if close_brace is None:
            continue

        pipeline_start = _skip_space(masked, close_brace + 1)
        if pipeline_start >= len(masked) or masked[pipeline_start] != "|":
            continue

        line, column = _line_column(text, pipeline_start)
        findings.append(
            Finding(
                line=line,
                column=column,
                message=(
                    "statement-form foreach output cannot be piped directly; "
                    "assign it first or wrap it in @(...)"
                ),
            )
        )

    return findings


def check_file(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{path}: unable to read PowerShell source: {exc}"]

    return [
        f"{path}:{item.line}:{item.column}: {item.message}"
        for item in find_invalid_foreach_pipelines(text)
    ]


def _iter_paths(raw_paths: list[str]) -> Iterator[Path]:
    for raw_path in raw_paths:
        path = Path(raw_path)
        if path.is_dir():
            yield from sorted(
                candidate
                for candidate in path.rglob("*")
                if candidate.suffix.lower() in {".ps1", ".psm1"}
            )
        else:
            yield path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reject statement-form PowerShell foreach blocks used as pipeline sources."
    )
    parser.add_argument("paths", nargs="+", help="PowerShell files or directories to check")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    failures: list[str] = []
    for path in _iter_paths(args.paths):
        if path.suffix.lower() not in {".ps1", ".psm1"}:
            continue
        if path.exists():
            failures.extend(check_file(path))
        else:
            failures.append(f"{path}: file does not exist")

    for failure in failures:
        print(failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
