#!/usr/bin/env python3

# Check that every changelog entry added since BASE has a {pr} reference.
# Existing entries are not checked because some of them predate this convention.
# With --require-entry, also fail if no entry was added since BASE.
# With --forbid-entry, fail if any entry was added since BASE.
# Usage:
#   check_changelog.py [--require-entry | --forbid-entry] BASE [changelog]
# e.g.
#   check_changelog.py --require-entry upstream/main

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
CHANGELOG = Path("docs/project/changelog.md")

# A top-level entry starts with "- " at column 0 and runs until the next
# top-level entry or heading.
ENTRY_START = re.compile(r"^(?=- |#)", re.M)
REFERENCE = re.compile(r"\{pr\}`\d+`")


def get_entries(text: str) -> list[str]:
    """Return the top-level entries of the changelog with whitespace normalized."""
    return [" ".join(e.split()) for e in ENTRY_START.split(text) if e.startswith("- ")]


def find_new_entries(base_text: str, text: str) -> list[str]:
    """Return the entries in text that are not in base_text."""
    base_entries = set(get_entries(base_text))
    return [e for e in get_entries(text) if e not in base_entries]


def find_missing_references(base_text: str, text: str) -> list[str]:
    """Return the entries not in base_text that have no {pr} reference."""
    return [e for e in find_new_entries(base_text, text) if not REFERENCE.search(e)]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check that new changelog entries have a {pr} reference"
    )
    parser.add_argument("base", help="git revision to compare against")
    parser.add_argument("changelog", nargs="?", type=Path, default=CHANGELOG)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--require-entry",
        action="store_true",
        help="fail if no changelog entry was added",
    )
    group.add_argument(
        "--forbid-entry",
        action="store_true",
        help="fail if any changelog entry was added",
    )
    args = parser.parse_args()

    base_text = subprocess.run(
        ["git", "show", f"{args.base}:{args.changelog.as_posix()}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    text = (ROOT / args.changelog).read_text()

    new_entries = find_new_entries(base_text, text)
    if args.require_entry and not new_entries:
        print(
            f"::error file={args.changelog}::No changelog entry was added. "
            "Add an entry, or apply the 'skip-changelog' label if the change "
            "is not user-facing."
        )
        return 1

    if args.forbid_entry and new_entries:
        for entry in new_entries:
            print(
                f"::error file={args.changelog}::The 'skip-changelog' label is "
                f"present but a changelog entry was added or modified: {entry[:80]}"
            )
        return 1

    missing = find_missing_references(base_text, text)
    for entry in missing:
        print(f"::error file={args.changelog}::Missing {{pr}} reference: {entry[:80]}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
