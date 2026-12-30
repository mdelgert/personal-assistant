"""Fail if the built page would load anything from another site."""

import re
import sys
from pathlib import Path

# Addresses that appear as text in library code and are never loaded.
TEXT_ONLY = {
    "backend.assistant-api.com",  # assistant-ui's paid cloud, contacted only if configured
    "base-ui.com",  # links in Base UI's error messages
    "github.com",  # links in react-markdown's error messages
    "json-schema.org",
    "react.dev",
    "www.assistant-ui.com",
    "www.w3.org",
}
LOADS = re.compile(
    r"""(?:src|href)\s*=\s*["']?(?:https?:)?//|url\(\s*["']?(?:https?:)?//|@import\s+["'](?:https?:)?//"""
)
HOST = re.compile(r"(?:https?|wss?)://([\w.-]+)")


def find_problems(dist: Path) -> list[str]:
    problems: list[str] = []
    files = [p for p in dist.rglob("*") if p.suffix in {".html", ".css", ".js"}]
    if not files:
        return [f"No built page in {dist}"]
    for path in files:
        text = path.read_text()
        if path.suffix != ".js" and LOADS.search(text):
            problems.append(f"{path.name} loads something from another site")
        if path.suffix == ".js":
            unknown = sorted(set(HOST.findall(text)) - TEXT_ONLY)
            problems += [f"{path.name} mentions an unreviewed host: {host}" for host in unknown]
    return problems


if __name__ == "__main__":
    found = find_problems(Path(sys.argv[1]))
    print("\n".join(found) or "The page loads nothing from other sites.")
    sys.exit(bool(found))
