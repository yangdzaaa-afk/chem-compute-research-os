"""Explicit Gaussian invocation/step boundaries, consuming complete log lines."""

from __future__ import annotations

import re

_BOUNDARY = re.compile(
    r"^\s*(?:Entering Gaussian System\b|"
    r"Link1:\s+Proceeding to internal job step number\s+\d+\b|--Link1--\s*$)",
    re.I,
)
_TERMINATION = re.compile(r"^\s*(?:Normal termination of Gaussian|Error termination\b)", re.I)


class GaussianLogBoundary:
    """A route alone is not a boundary: generated Opt/Freq routes can repeat."""

    def __init__(self) -> None:
        self.line_number = 0
        self.start_line = 1
        self.segment_count = 1
        self.has_content = False
        self.terminated = False

    def consume_line(self, line: str) -> bool:
        self.line_number += 1
        explicit = bool(_BOUNDARY.match(line))
        new_route = line.lstrip().startswith("#") and self.terminated
        boundary = self.has_content and (explicit or new_route)
        if boundary:
            self.start_line = self.line_number
            self.segment_count += 1
            self.has_content = False
            self.terminated = False
        if not explicit and line.strip():
            self.has_content = True
        if _TERMINATION.match(line):
            self.terminated = True
        return boundary


def current_gaussian_segment_text(text: str) -> str:
    """Select a supplied excerpt with the same boundaries as the full parser."""
    boundary = GaussianLogBoundary()
    lines = text.splitlines(keepends=True)
    for line in lines:
        boundary.consume_line(line)
    return "".join(lines[boundary.start_line - 1 :])
