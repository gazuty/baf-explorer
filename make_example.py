#!/usr/bin/env python3
"""Write an invented file in the ``.baf`` layout, for trying the explorer.

Every value is a placeholder that says what kind of line it is.  The result
has the layout of a Bet Angel rules file and none of its meaning: Bet Angel
will not open it, and it describes no real rule.
"""

from __future__ import annotations

import sys
from pathlib import Path

from baf_explorer import (
    DEFAULT_HEADER_LINES,
    DEFAULT_SETTINGS_LINES,
    DEFAULT_TRAILER_LINES,
    KNOWN_FORMAT,
)

# Parameter lines of each invented condition, per rule.
EXAMPLE_RULES = [[2, 0], [3]]


def example_lines(rules: list[list[int]] = EXAMPLE_RULES) -> list[str]:
    """Build the lines of an invented file with the given conditions."""
    lines = [KNOWN_FORMAT]
    lines += [f"header-{n}" for n in range(2, DEFAULT_HEADER_LINES)]
    lines.append(str(len(rules)))
    for rule, conditions in enumerate(rules, start=1):
        lines += [f"r{rule}-setting-{n}" for n in range(1, DEFAULT_SETTINGS_LINES)]
        lines.append(str(len(conditions)))
        for condition, size in enumerate(conditions, start=1):
            lines.append(f"PLACEHOLDER_TYPE_{condition}")
            lines.append(f"Placeholder description {condition} of rule {rule}")
            lines.append(str(size))
            lines += [f"r{rule}-c{condition}-parameter-{n}" for n in range(1, size + 1)]
        lines += [f"r{rule}-trailing-{n}" for n in range(1, DEFAULT_TRAILER_LINES + 1)]
    return lines


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0].startswith("-"):
        print("usage: make_example.py OUTPUT_FILE", file=sys.stderr)
        return 2
    # Bet Angel writes Windows line endings.
    content = ("\r\n".join(example_lines()) + "\r\n").encode("ascii")
    try:
        # "x": never write over a file that exists; it may be real rules.
        with Path(args[0]).open("xb") as output:
            output.write(content)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
