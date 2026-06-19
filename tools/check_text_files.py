from __future__ import annotations

import sys
from pathlib import Path


def check_file(path: Path) -> list[str]:
    data = path.read_bytes()
    if b"\0" in data:
        return []
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return []

    failures: list[str] = []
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
