#!/usr/bin/env python3
"""Draw the council roster as a row of chairs, in plain ASCII.

  roster.py codex gemini claude --empty grok="not signed in"

Seated providers get a chair, a provider that failed its check gets an empty
space and its reason, and the last chair is always the user's. Model, effort
and source are not drawn: they stay in the roster line under the picture.
"""

import argparse
import sys
import textwrap

SEATS = ("codex", "grok", "gemini", "claude")
CELL = 15
WIDTH = 80

CHAIR = (
    "  .-----.  ",
    "  | ||| |  ",
    ".-+-----+-.",
    "| '-----' |",
    "|         |",
)
YOURS = (
    "  .-----.  ",
    "  |#|||#|  ",
    ".-+-----+-.",
    "| '#####' |",
    "|         |",
)
EMPTY = (
    "           ",
    "           ",
    "           ",
    "           ",
    ".         .",
)


def draw(seated, empty):
    """Return the picture. `empty` maps a provider to why it is missing."""
    row = [(name, CHAIR if name in seated else EMPTY) for name in SEATS if name in seated or name in empty]
    row.append(("YOU", YOURS))
    lines = ["".join(art[i].center(CELL) for _, art in row).rstrip() for i in range(len(CHAIR))]
    lines.append("".join(name.center(CELL) for name, _ in row).rstrip())
    notes = []
    for name in SEATS:
        if name in empty:
            reason = " ".join(empty[name].split())
            notes += textwrap.wrap(f"{name} is not here: {reason}", WIDTH - 2, initial_indent="  ", subsequent_indent="    ")
    return "\n".join(lines + ([""] + notes if notes else []))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Draw the council roster as chairs.")
    parser.add_argument("seated", nargs="*", metavar="seat", help="providers that passed their check: " + ", ".join(SEATS))
    parser.add_argument("--empty", action="append", default=[], metavar="SEAT=REASON", help="a provider that failed, and why")
    args = parser.parse_args(argv)
    empty = {}
    for item in args.empty:
        name, _, reason = item.partition("=")
        if not reason.strip():
            parser.error(f"--empty needs SEAT=REASON, got {item!r}")
        empty[name] = reason
    for name in [*args.seated, *empty]:
        if name not in SEATS:
            parser.error(f"unknown seat {name!r}, expected one of: {', '.join(SEATS)}")
    both = [name for name in args.seated if name in empty]
    if both:
        parser.error(f"{both[0]} cannot be both seated and empty")
    print(draw(args.seated, empty))


if __name__ == "__main__":
    sys.exit(main())
