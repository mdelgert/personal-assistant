"""Fail if anything but the app's own image could be pushed to a registry.

We never host anyone else's software: see "Published images" in AGENTS.md. Two things are checked:
- which jobs may write packages. Without that permission GitHub refuses a push;
- every command that pushes, in the workflows, scripts, Dockerfiles, Makefile and Compose files.
"""

import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

APP = "ghcr.io/mdelgert/personal-assistant"
PUBLISHER = (".github/workflows/publish.yml", "app")  # the only job that may publish
TAG = r"(\$\{\{ github\.sha \}\}|[0-9a-f]{40}|v\d+(\.\d+)+|latest)"
PLACES = (
    ".github/**/*",
    "scripts/**/*",
    "docker/**/*",
    "*Dockerfile",
    "Makefile",
    "compose*",
    "*.json",
)

PUSH = re.compile(r"\b(?:docker|podman|nerdctl|buildah)\s+(?:image\s+)?push\s+(.*)")
# Ways to push that nothing here needs. The app's image is pushed with a plain `docker push`.
OTHER_WAYS = re.compile(
    r"--push\b"
    r"|\bpush\s*[:=]\s*[\"']?(?:true|\$)"  # docker/build-push-action, and --output with push=true
    r"|\b(?:compose|manifest|buildx)\b.*\s(?:push|imagetools\s+create)\b"
    r"|(?:cache-to|output|-o)\b.*type=registry"
    r"|\b(?:skopeo|crane|oras|regctl|helm)\s.*\b(?:push|copy|cp|sync|append|attach)\b"
    r"|\b(?:npm|pnpm|yarn|uv)\s+publish\b|\btwine\s+upload\b"
)


def commands(text: str) -> Iterator[str]:
    """Each line without comments, with the lines that a backslash continues joined."""
    for line in re.sub(r"\\\n\s*", " ", text).splitlines():
        if not line.lstrip().startswith("#"):
            yield line.strip()


def push_problems(name: str, text: str) -> list[str]:
    images = set(re.findall(r"\bIMAGE\s*[:=]\s*(.+)", text))
    image = images.pop() if len(images) == 1 else ""
    problems: list[str] = []
    for line in commands(text):
        if OTHER_WAYS.search(line):
            problems.append(f"Publishes in a way that isn't allowed: {line}")
        elif found := PUSH.search(line):
            target = found[1].strip().replace('"', "")
            target = target.replace("${IMAGE%:*}", image.rpartition(":")[0]).replace(
                "$IMAGE", image
            )
            if name != PUBLISHER[0] or not re.fullmatch(re.escape(APP) + ":" + TAG, target):
                problems.append(f"Only the app's image may be published: {line}")
    return problems


def may_write_packages(permissions: Any) -> bool:
    if isinstance(permissions, dict):
        return permissions.get("packages") == "write"
    return permissions == "write-all"


def permission_problems(name: str, text: str) -> list[str]:
    workflow = yaml.safe_load(text)
    problems = [] if "permissions" in workflow else ["The workflow must name its permissions"]
    if may_write_packages(workflow.get("permissions")):
        problems.append("Only one job may write packages, not the whole workflow")
    problems += [
        f"This job may not write packages: {job}"
        for job, settings in workflow["jobs"].items()
        if may_write_packages(settings.get("permissions")) and (name, job) != PUBLISHER
    ]
    return problems


def find_problems(root: Path) -> list[str]:
    problems: list[str] = []
    files = {p for place in PLACES for p in root.glob(place) if p.is_file()}
    # This file holds the patterns themselves, and runs no command.
    for path in sorted(files - {root / "scripts/check_published.py"}):
        name = path.relative_to(root).as_posix()
        text = path.read_text(errors="replace")
        found = push_problems(name, text)
        if name.startswith(".github/workflows/"):
            found += permission_problems(name, text)
        problems += [f"{name}: {problem}" for problem in found]
    return problems


if __name__ == "__main__":
    found = find_problems(Path(__file__).resolve().parent.parent)
    print("\n".join(found) or "Only the app's image is published.")
    sys.exit(bool(found))
