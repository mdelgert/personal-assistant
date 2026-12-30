"""Fail a pull request while an older one is open. Dependabot is exempt.

Reads `gh pr list --json number,author,title` on stdin; takes this PR's number.
"""

import json
import sys
from typing import Any

BOTS = {"app/dependabot", "dependabot[bot]"}


def blocking(prs: list[dict[str, Any]], number: int) -> list[dict[str, Any]]:
    people = [pr for pr in prs if pr["author"]["login"] not in BOTS]
    if number not in {pr["number"] for pr in people}:
        return []
    return [pr for pr in people if pr["number"] < number]


if __name__ == "__main__":
    older = blocking(json.load(sys.stdin), int(sys.argv[1]))
    for pr in older:
        print(f"#{pr['number']} is still open: {pr['title']}")
    if older:
        print("One implementation at a time. Merge or close it, then re-run this check.")
        sys.exit(1)
    print("No older pull request is open.")
