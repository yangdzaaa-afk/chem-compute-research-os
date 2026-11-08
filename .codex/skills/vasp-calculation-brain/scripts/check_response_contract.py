#!/usr/bin/env python3
"""Check JSON envelopes or rendered Markdown recommendation fields."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vasp_brain.response_contract import check_markdown_response, check_response


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("response", type=Path, nargs="?", help="response file; omit when using --markdown-stdin")
    parser.add_argument("--markdown", action="store_true", help="validate a rendered Markdown answer")
    parser.add_argument(
        "--markdown-stdin",
        action="store_true",
        help="validate the exact rendered Markdown draft read from standard input",
    )
    args = parser.parse_args()
    if args.markdown_stdin and args.response:
        parser.error("provide either a response file or --markdown-stdin, not both")
    if not args.markdown_stdin and not args.response:
        parser.error("provide a response file or --markdown-stdin")
    if args.markdown_stdin and not args.markdown:
        parser.error("--markdown-stdin requires --markdown")
    if args.markdown_stdin:
        result = check_markdown_response(sys.stdin.read())
    elif args.markdown:
        result = check_markdown_response(args.response.read_text(encoding="utf-8"))
    else:
        result = check_response(json.loads(args.response.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
