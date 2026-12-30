#!/usr/bin/env python3
"""Explore the layout of a Bet Angel automation rules file (``.baf``).

This tool knows how the file is laid out and nothing about what any setting
means.  It does two things:

``show``
    Split a file into its header, rules and conditions, and print every line
    with its position, so each value can be referred to by a stable address
    such as "rule 2, settings line 5".

``diff``
    Compare two files address by address.  Change one setting in Bet Angel,
    save the rules under a new name, and the diff shows which line holds
    that setting.

Layout (worked out for file format 34.0; other versions may differ)
-------------------------------------------------------------------
The file is plain text with one value per line:

* A header.  Its first line is the file format and its last line is the
  number of rules.
* Per rule: a block of settings whose last line is the number of
  conditions, then the conditions, then a trailing block of fixed length.
* Per condition: a type, the description the rules editor shows, the number
  of parameter lines, then the parameters.

The three block lengths are options, so the tool can be pointed at a file
of another version once its lengths are known.  A walk that does not fit
stops with the line number.  A walk that fits is good evidence the lengths
are right, not proof: check them on a file with several rules and conditions.

The output contains the settings of the file it reads.  Treat it as you
would the file itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

KNOWN_FORMAT = "34.0"
DEFAULT_HEADER_LINES = 9
DEFAULT_SETTINGS_LINES = 49
DEFAULT_TRAILER_LINES = 88

# The three lines every condition starts with, in order.
CONDITION_LEAD = ("type", "description", "parameter count")

LENGTHS_HINT = (
    "The block lengths may not suit this file; see the options under 'show --help'."
)


class LayoutError(Exception):
    """The file does not fit the layout the walk was told to expect."""


@dataclass(frozen=True)
class Layout:
    """Block lengths, in lines, of the layout to walk."""

    header_lines: int = DEFAULT_HEADER_LINES
    settings_lines: int = DEFAULT_SETTINGS_LINES
    trailer_lines: int = DEFAULT_TRAILER_LINES

    def __post_init__(self) -> None:
        for name in ("header_lines", "settings_lines", "trailer_lines"):
            # Header and settings each end in a count, so need a line to hold it.
            least = 0 if name == "trailer_lines" else 1
            if getattr(self, name) < least:
                raise LayoutError(f"{name.replace('_', ' ')} must be at least {least}")


@dataclass(frozen=True)
class Entry:
    """One line of the file and where it sits in the layout.

    ``address`` is stable across files with the same layout: two files that
    differ in one setting differ at one address, even when a rule elsewhere
    in the file has gained or lost a condition.
    """

    line: int
    address: tuple[str | int, ...]
    value: str

    @property
    def label(self) -> str:
        return describe_address(self.address)


def describe_address(address: tuple[str | int, ...]) -> str:
    """Put an address into words."""
    if address[0] == "header":
        return f"header line {address[1]}"
    rule = f"rule {address[1]}"
    if address[2] == "settings":
        return f"{rule}, settings line {address[3]}"
    if address[2] == "trailer":
        return f"{rule}, trailing line {address[3]}"
    condition = f"{rule}, condition {address[3]}"
    if address[4] == "parameter":
        return f"{condition}, parameter {address[5]}"
    return f"{condition}, {address[4]}"


def read_lines(path: Path) -> list[str]:
    """Read a file's lines, without their line endings.

    Bet Angel writes plain text.  A byte-order mark is dropped.  Text that
    is not UTF-8 is read as Latin-1, which gives every byte its own
    character, so an unusual byte neither stops the walk nor makes two
    different values look the same.

    Only CR LF, LF and CR end a line.  ``str.splitlines`` would also break
    on characters such as U+2028 inside a value and shift every later line.
    """
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # the file's final line ending, not an empty last line
    return lines


def _count(text: str, what: str, line: int) -> int:
    """Read a line that must hold a count."""
    if not (text.isascii() and text.isdigit()) or len(text) > 6:
        raise LayoutError(
            f"line {line} should hold {what} but holds {text!r}. {LENGTHS_HINT}"
        )
    return int(text)


def walk(lines: list[str], layout: Layout = Layout()) -> list[Entry]:
    """Give every line of a file its address.

    Raises:
        LayoutError: a count is not a number, the file ends inside a block,
            or lines are left over after the last rule.
    """
    entries: list[Entry] = []
    position = 0

    def take(count: int, what: str) -> list[tuple[int, str]]:
        nonlocal position
        end = position + count
        if end > len(lines):
            raise LayoutError(
                f"the file ends inside {what}: it has {len(lines)} lines and "
                f"line {end} was expected. {LENGTHS_HINT}"
            )
        chunk = [(index + 1, lines[index]) for index in range(position, end)]
        position = end
        return chunk

    header = take(layout.header_lines, "the header")
    for offset, (line, value) in enumerate(header, start=1):
        entries.append(Entry(line, ("header", offset), value))
    last_line, last_value = header[-1]
    rules = _count(last_value, "the number of rules", last_line)

    for rule in range(1, rules + 1):
        settings = take(layout.settings_lines, f"the settings of rule {rule}")
        for offset, (line, value) in enumerate(settings, start=1):
            entries.append(Entry(line, ("rule", rule, "settings", offset), value))
        last_line, last_value = settings[-1]
        conditions = _count(
            last_value, f"the number of conditions of rule {rule}", last_line
        )

        for condition in range(1, conditions + 1):
            where = f"condition {condition} of rule {rule}"
            lead = take(len(CONDITION_LEAD), where)
            for part, (line, value) in zip(CONDITION_LEAD, lead):
                entries.append(
                    Entry(line, ("rule", rule, "condition", condition, part), value)
                )
            size_line, size_value = lead[-1]
            size = _count(size_value, f"the parameter count of {where}", size_line)
            for offset, (line, value) in enumerate(take(size, where), start=1):
                entries.append(
                    Entry(
                        line,
                        ("rule", rule, "condition", condition, "parameter", offset),
                        value,
                    )
                )

        trailer = take(layout.trailer_lines, f"the trailing block of rule {rule}")
        for offset, (line, value) in enumerate(trailer, start=1):
            entries.append(Entry(line, ("rule", rule, "trailer", offset), value))

    if position != len(lines):
        raise LayoutError(
            f"{len(lines) - position} lines are left over after the last rule, "
            f"from line {position + 1}. {LENGTHS_HINT}"
        )
    return entries


def check_format(entries: list[Entry], any_version: bool) -> None:
    """Refuse a file of a format the default lengths were not worked out for."""
    found = entries[0].value
    if found != KNOWN_FORMAT and not any_version:
        raise LayoutError(
            f"the file's first line (its format) is {found!r}; the layout was "
            f"worked out for {KNOWN_FORMAT!r}. Pass --any-version to walk it "
            "anyway, and check the result against the rules editor."
        )


def load(path: Path, layout: Layout, any_version: bool) -> list[Entry]:
    """Read and walk one file, naming the file in any error."""
    try:
        lines = read_lines(path)
        if not lines:
            raise LayoutError("the file is empty")
        # The format is line 1 whatever the block lengths, so check it first:
        # a file of another version should be reported as such, not as a
        # layout that does not fit.
        check_format([Entry(1, ("header", 1), lines[0])], any_version)
        return walk(lines, layout)
    except LayoutError as exc:
        raise LayoutError(f"{path}: {exc}") from exc


# ---------------------------------------------------------------------------
# show
# ---------------------------------------------------------------------------


def show_text(entries: list[Entry]) -> str:
    """Set a walked file out for reading, one line per value."""
    out: list[str] = []
    previous: tuple[str | int, ...] | None = None
    for entry in entries:
        block = _block(entry.address)
        if block != previous:
            out.append("")
            out.append(_heading(block))
            previous = block
        out.append(f"  {entry.line:>5}  {_within(entry.address):<18} {entry.value!r}")
    return "\n".join(out).lstrip("\n") + "\n"


def _block(address: tuple[str | int, ...]) -> tuple[str | int, ...]:
    """The block an address belongs to: the part that gets one heading."""
    if address[0] == "header":
        return ("header",)
    if address[2] == "condition":
        return address[:4]
    return address[:3]


def _heading(block: tuple[str | int, ...]) -> str:
    if block == ("header",):
        return "Header"
    if block[2] == "settings":
        return f"Rule {block[1]}: settings"
    if block[2] == "trailer":
        return f"Rule {block[1]}: trailing block"
    return f"Rule {block[1]}: condition {block[3]}"


def _within(address: tuple[str | int, ...]) -> str:
    """An address's position inside its block."""
    if address[0] == "header":
        return f"line {address[1]}"
    if address[2] in ("settings", "trailer"):
        return f"line {address[3]}"
    if address[4] == "parameter":
        return f"parameter {address[5]}"
    return str(address[4])


def show_json(entries: list[Entry]) -> str:
    return json.dumps(
        [
            {"line": e.line, "address": list(e.address), "label": e.label, "value": e.value}
            for e in entries
        ],
        indent=2,
    )


# ---------------------------------------------------------------------------
# diff
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Difference:
    """One address whose value differs, or exists in only one file."""

    address: tuple[str | int, ...]
    first: Entry | None
    second: Entry | None

    @property
    def label(self) -> str:
        return describe_address(self.address)


_SECTION_ORDER = {"settings": 0, "condition": 1, "trailer": 2}


def layout_order(address: tuple[str | int, ...]) -> tuple[int, ...]:
    """A sort key that puts addresses in the order they sit in a file."""
    if address[0] == "header":
        return (0, int(address[1]))
    key = (1, int(address[1]), _SECTION_ORDER[str(address[2])])
    if address[2] != "condition":
        return (*key, int(address[3]))
    if address[4] == "parameter":
        return (*key, int(address[3]), len(CONDITION_LEAD), int(address[5]))
    return (*key, int(address[3]), CONDITION_LEAD.index(str(address[4])))


def compare(first: list[Entry], second: list[Entry]) -> list[Difference]:
    """List the addresses at which two walked files differ, in layout order.

    An address found in only one file takes its place among the others, so
    a condition added to rule 1 is listed before a change in rule 2.
    """
    one = {entry.address: entry for entry in first}
    two = {entry.address: entry for entry in second}
    differences = [
        Difference(address, one.get(address), two.get(address))
        for address in one.keys() | two.keys()
        if address not in one
        or address not in two
        or one[address].value != two[address].value
    ]
    return sorted(differences, key=lambda difference: layout_order(difference.address))


def diff_text(differences: list[Difference], first_name: str, second_name: str) -> str:
    if not differences:
        return "No differences.\n"
    out = [f"{len(differences)} difference(s). '<' is {first_name}, '>' is {second_name}.", ""]
    for difference in differences:
        out.append(difference.label)
        for mark, entry in (("<", difference.first), (">", difference.second)):
            if entry is None:
                out.append(f"  {mark} (not in this file)")
            else:
                out.append(f"  {mark} line {entry.line}: {entry.value!r}")
    return "\n".join(out) + "\n"


def diff_json(differences: list[Difference]) -> str:
    def side(entry: Entry | None) -> dict[str, object] | None:
        return None if entry is None else {"line": entry.line, "value": entry.value}

    return json.dumps(
        [
            {
                "address": list(d.address),
                "label": d.label,
                "first": side(d.first),
                "second": side(d.second),
            }
            for d in differences
        ],
        indent=2,
    )


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Explore the layout of a Bet Angel automation rules file (.baf).",
    )
    epilog = (
        "If a walk does not fit, the file may be of another version. Open it "
        "in a text editor, find where the second rule starts, and pass the "
        "block lengths you count with the options above."
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--header-lines",
        type=int,
        default=DEFAULT_HEADER_LINES,
        help="lines in the header, the last being the number of rules (default %(default)s)",
    )
    common.add_argument(
        "--settings-lines",
        type=int,
        default=DEFAULT_SETTINGS_LINES,
        help=(
            "lines in each rule's settings, the last being the number of "
            "conditions (default %(default)s)"
        ),
    )
    common.add_argument(
        "--trailer-lines",
        type=int,
        default=DEFAULT_TRAILER_LINES,
        help="lines in each rule's trailing block (default %(default)s)",
    )
    common.add_argument(
        "--any-version",
        action="store_true",
        help=f"walk a file whose format is not {KNOWN_FORMAT}",
    )
    common.add_argument("--json", action="store_true", help="print JSON instead of text")

    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser(
        "show",
        parents=[common],
        epilog=epilog,
        help="print every line of a file with its address",
    )
    show.add_argument("file", type=Path)
    diff = commands.add_parser(
        "diff",
        parents=[common],
        epilog=epilog,
        help="list the addresses at which two files differ",
    )
    diff.add_argument("first", type=Path)
    diff.add_argument("second", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command line.  Returns 0, 1 (the two files differ) or 2 (error)."""
    args = build_parser().parse_args(argv)
    # A value may hold a character the console cannot show (a redirected
    # Windows console is often not UTF-8). Print it escaped, not crash.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    try:
        layout = Layout(args.header_lines, args.settings_lines, args.trailer_lines)
        if args.command == "show":
            entries = load(args.file, layout, args.any_version)
            sys.stdout.write(show_json(entries) + "\n" if args.json else show_text(entries))
            return 0
        first = load(args.first, layout, args.any_version)
        second = load(args.second, layout, args.any_version)
    except (LayoutError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    differences = compare(first, second)
    if args.json:
        sys.stdout.write(diff_json(differences) + "\n")
    else:
        sys.stdout.write(diff_text(differences, str(args.first), str(args.second)))
    return 1 if differences else 0


if __name__ == "__main__":
    sys.exit(main())
