"""Keep the versions in docs/STACK.md the same as the pinned ones.

It looks only at `name` 1.2.3, so the rest of the page is free to say anything.
"""

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs/STACK.md"
SHOWN = re.compile(r"`([^`\s]+)` (\d+(?:\.\d+)+)")


def pinned(root: Path = ROOT) -> dict[str, str]:
    package = json.loads((root / "frontend/package.json").read_text())
    versions: dict[str, str] = package["dependencies"] | package["devDependencies"]
    versions |= tomllib.loads((root / "mise.toml").read_text())["tools"]
    for name in ("Dockerfile", "docker/test.Dockerfile"):
        text = (root / name).read_text()
        versions |= dict(re.findall(r"^FROM \S+/([\w-]+):v?([\d.]+)", text, re.MULTILINE))
    locked = tomllib.loads((root / "backend/uv.lock").read_text())["package"]
    return versions | {each["name"]: each["version"] for each in locked if "version" in each}


def corrected(page: str, versions: dict[str, str]) -> str:
    # A name that isn't pinned anywhere stands out, and fails the check until it is removed.
    return SHOWN.sub(lambda found: f"`{found[1]}` {versions.get(found[1], 'is gone')}", page)


if __name__ == "__main__":
    before = PAGE.read_text()
    after = corrected(before, pinned())
    if sys.argv[1:] == ["write"]:
        PAGE.write_text(after)
    elif before != after:
        old, new = before.splitlines(), after.splitlines()
        print("\n".join(line for line in new if line not in old))
        sys.exit("docs/STACK.md has other versions than the lock files. Run: make stack")
