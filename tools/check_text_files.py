from __future__ import annotations

import sys
from pathlib import Path

WINDOWS_SCRIPT_SUFFIXES = {".bat", ".cmd", ".ps1"}
DOCUMENT_TEXT_SUFFIXES = {".md", ".rst", ".txt"}
DOCUMENT_TEXT_NAMES = {
    "AGENTS",
    "CODEOWNERS",
    "CONTRIBUTING",
    "MANIFEST",
    "README",
    "SECURITY",
    "THIRD_PARTY_NOTICES",
}


def allows_crlf(path: Path) -> bool:
    return path.suffix.lower() in WINDOWS_SCRIPT_SUFFIXES


def is_document_text(path: Path) -> bool:
    if path.suffix.lower() in DOCUMENT_TEXT_SUFFIXES:
        return True
    if path.name in DOCUMENT_TEXT_NAMES:
        return True
    return path.suffix.lower() == ".md" and path.stem in DOCUMENT_TEXT_NAMES


def has_literal_backtick_n_outside_code(text: str) -> bool:
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        search_from = 0
        while True:
            index = line.find("`n", search_from)
            if index == -1:
                break
            closing_index = line.find("`", index + 1)
            if closing_index == -1:
                return True
            search_from = closing_index + 1
    return False


def check_file(path: Path) -> list[str]:
    data = path.read_bytes()
    if b"\0" in data:
        return []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return []

    failures: list[str] = []
    if b"\r\n" in data and not allows_crlf(path):
        failures.append(f"{path}: CRLF line endings are not allowed; use LF")

    if is_document_text(path) and has_literal_backtick_n_outside_code(text):
        failures.append(f"{path}: literal `n sequence in documentation text")

    if text and not text.endswith(("\n", "\r\n")):
        failures.append(f"{path}: missing final newline")

    for line_number, line in enumerate(text.splitlines(keepends=True), start=1):
        content = line.rstrip("\r\n")
        if content.rstrip(" \t") != content:
            failures.append(f"{path}:{line_number}: trailing whitespace")
    return failures


def main(argv: list[str]) -> int:
    failures: list[str] = []
    for raw_path in argv:
        path = Path(raw_path)
        if path.exists():
            failures.extend(check_file(path))
    for failure in failures:
        print(failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
