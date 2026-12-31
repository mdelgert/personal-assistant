"""Fail on anything that is not pinned to an exact version."""

import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

EXACT = r"\d+(\.\d+)+([.-]?(a|b|rc|alpha|beta|post|dev)[.\d]*)?"
PY_PIN = re.compile(rf"[\w.-]+(\[[\w,-]+\])?=={EXACT}(\s*;.*)?")
IMAGE_PIN = re.compile(r"[^\s:@/]+(:\d+)?(/[^\s:@/]+)*:(?!latest)[\w.-]+@sha256:[0-9a-f]{64}")
ACTION_PIN = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}")
JS_SECTIONS = ("dependencies", "devDependencies", "optionalDependencies")


def python_problems(text: str) -> list[str]:
    data = tomllib.loads(text)
    project: dict[str, Any] = data.get("project", {})
    requirements: list[Any] = list(project.get("dependencies", []))
    for group in (
        project.get("optional-dependencies", {}),
        data.get("dependency-groups", {}),
    ):
        for items in group.values():
            requirements += items
    requirements += data.get("build-system", {}).get("requires", [])
    return [
        f"Python dependency is not exact: {item}"
        for item in requirements
        if isinstance(item, str) and not PY_PIN.fullmatch(item)
    ]


def javascript_problems(text: str) -> list[str]:
    data = json.loads(text)
    problems = [
        f"JavaScript dependency is not exact: {name} {version}"
        for section in JS_SECTIONS
        for name, version in data.get(section, {}).items()
        if not re.fullmatch(EXACT, version)
    ]
    if not re.fullmatch(rf"pnpm@{EXACT}", data.get("packageManager", "")):
        problems.append("packageManager must be an exact pnpm version")
    return problems


def dockerfile_problems(text: str) -> list[str]:
    # A build argument with no default: whoever builds must say which image.
    arguments = {f"${name}" for name in re.findall(r"^ARG (\w+)$", text, re.MULTILINE)}
    stages = set(re.findall(r"^FROM\s+\S+\s+AS\s+(\S+)", text, re.MULTILINE | re.IGNORECASE))
    images = re.findall(r"^FROM\s+(?:--\S+\s+)*(\S+)", text, re.MULTILINE | re.IGNORECASE)
    images += re.findall(r"^COPY\s+.*--from=(\S+)", text, re.MULTILINE | re.IGNORECASE)
    return [
        f"Image needs a version and a digest: {image}"
        for image in images
        if image not in stages | arguments and not IMAGE_PIN.fullmatch(image)
    ]


def compose_problems(text: str) -> list[str]:
    return [
        f"Compose image needs a version and a digest: {image}"
        for image in re.findall(r"^\s*image:\s*[\"']?([^\s\"']+)", text, re.MULTILINE)
        if not image.startswith("${") and not IMAGE_PIN.fullmatch(image)
    ]


def workflow_problems(text: str) -> list[str]:
    problems = [
        f"Action must use a full commit: {action}"
        for action in re.findall(r"^\s*(?:-\s+)?uses:\s*[\"']?([^\s\"'#]+)", text, re.MULTILINE)
        if not action.startswith("./") and not ACTION_PIN.fullmatch(action)
    ]
    problems += [
        f"Runner must name a version: {runner}"
        for runner in re.findall(r"runs-on:\s*(\S+)", text)
        if runner.endswith("-latest")
    ]
    return problems


def version_problems(root: Path) -> list[str]:
    """The same tool must have the same version everywhere."""
    tools = tomllib.loads((root / "mise.toml").read_text())["tools"]
    package = json.loads((root / "frontend/package.json").read_text())
    test_image = (root / "docker/test.Dockerfile").read_text()
    release_image = (root / "Dockerfile").read_text()
    playwright = package["devDependencies"]["@playwright/test"]
    expected = [
        ("frontend/package.json", json.dumps(package), f"pnpm@{tools['pnpm']}"),
        ("frontend/package.json", json.dumps(package), f'"node": "{tools["node"]}"'),
        ("docker/test.Dockerfile", test_image, f"playwright:v{playwright}-"),
        (
            "docker/test.Dockerfile",
            test_image,
            f"uv python install {tools['python']}\n",
        ),
        ("docker/test.Dockerfile", test_image, f"--python {tools['python']}\n"),
        ("Dockerfile", release_image, f"python:{tools['python']}-"),
        (
            "docker/gpu.Dockerfile",
            (root / "docker/gpu.Dockerfile").read_text(),
            f"astral-sh/uv:{tools['uv']}@",
        ),
    ]
    for name, text in (
        ("docker/test.Dockerfile", test_image),
        ("Dockerfile", release_image),
    ):
        expected += [
            (name, text, f"node:{tools['node']}-"),
            (name, text, f"astral-sh/uv:{tools['uv']}@"),
            (name, text, f"pnpm@{tools['pnpm']}"),
        ]
    return [
        f"{name} should contain {want.strip()}" for name, text, want in expected if want not in text
    ]


def find_problems(root: Path) -> list[str]:
    checks = [
        (python_problems, [root / "backend/pyproject.toml"]),
        (javascript_problems, [root / "frontend/package.json"]),
        (dockerfile_problems, [root / "Dockerfile", *root.glob("docker/*Dockerfile")]),
        (compose_problems, list(root.glob("compose*.y*ml"))),
        (workflow_problems, list((root / ".github").glob("*/*.y*ml"))),
    ]
    problems = [
        f"{path.relative_to(root)}: {problem}"
        for check, paths in checks
        for path in paths
        for problem in check(path.read_text())
    ]
    return problems + version_problems(root)


if __name__ == "__main__":
    found = find_problems(Path(__file__).resolve().parent.parent)
    print("\n".join(found) or "All versions are pinned.")
    sys.exit(bool(found))
