"""The checks that guard the repository must themselves fail when they should."""

import json
from pathlib import Path
from typing import Any

import pytest
from check_issue_forms import form_problems
from check_offline import find_problems as offline_problems
from check_pins import (
    compose_problems,
    dockerfile_problems,
    javascript_problems,
    python_problems,
    workflow_problems,
)
from check_single_pr import blocking
from stack import corrected, pinned

DIGEST = "sha256:" + "a" * 64
COMMIT = "b" * 40


@pytest.mark.parametrize("spec", ["a>=1.0", "a", "a~=1.2", "a==1.*", "a==1.0,<2", "a[x]>1.0"])
def test_python_ranges_fail(spec: str) -> None:
    assert python_problems(f'[project]\ndependencies = ["{spec}"]')
    assert python_problems(f'[dependency-groups]\ndev = ["{spec}"]')


def test_exact_python_versions_pass() -> None:
    assert not python_problems('[project]\ndependencies = ["a==1.0", "b[x,y]==2.1.0rc1"]')


@pytest.mark.parametrize("spec", ["^1.0.0", "~1.0.0", "*", "latest", ">=1.0.0", "1.x"])
def test_javascript_ranges_fail(spec: str) -> None:
    package = {"packageManager": "pnpm@1.2.3", "dependencies": {"a": spec}}
    assert javascript_problems(json.dumps(package))
    package["dependencies"] = {"a": "1.0.0"}
    assert not javascript_problems(json.dumps(package))


@pytest.mark.parametrize("image", ["node", "node:26", "node:latest", f"node:latest@{DIGEST}"])
def test_unpinned_images_fail(image: str) -> None:
    assert dockerfile_problems(f"FROM {image} AS x\n")
    assert dockerfile_problems(f"COPY --from={image} /a /b\n")
    assert compose_problems(f"services:\n  a:\n    image: {image}\n")


def test_a_long_image_name_is_refused() -> None:
    """A careless pattern would try every way to divide it, and never finish."""
    assert dockerfile_problems(f"FROM {'!/' * 60}\n")


def test_pinned_images_and_stages_pass() -> None:
    assert not dockerfile_problems(
        f"FROM r.io/a/node:26.1@{DIGEST} AS x\nFROM x\nCOPY --from=x /a /b\n"
    )


@pytest.mark.parametrize("line", ["- uses: actions/checkout@v7", "runs-on: ubuntu-latest"])
def test_unpinned_workflows_fail(line: str) -> None:
    assert workflow_problems(f"    {line}\n")


def test_pinned_workflows_pass() -> None:
    assert not workflow_problems(
        f"  - uses: actions/checkout@{COMMIT} # v7\n  runs-on: ubuntu-24.04\n"
    )


def pr(number: int, login: str = "owner") -> dict[str, Any]:
    return {"number": number, "title": "t", "author": {"login": login}}


def test_only_the_newer_pr_is_blocked() -> None:
    prs = [pr(4), pr(7)]
    assert [p["number"] for p in blocking(prs, 7)] == [4]
    assert not blocking(prs, 4)


def test_dependabot_neither_blocks_nor_is_blocked() -> None:
    prs = [pr(4, "app/dependabot"), pr(7), pr(9, "app/dependabot")]
    assert not blocking(prs, 7)
    assert not blocking(prs, 9)


def test_page_that_loads_a_remote_file_fails(tmp_path: Path) -> None:
    page = tmp_path / "index.html"
    page.write_text('<script src="https://cdn.example.com/a.js"></script>')
    assert offline_problems(tmp_path)
    page.write_text('<script src="/a.js"></script>')
    assert not offline_problems(tmp_path)


def test_hosts_reviewed_for_one_library_are_new_elsewhere(tmp_path: Path) -> None:
    text = 'open("https://twitter.com/someone")'
    (tmp_path / "swagger-ui-bundle.js").write_text(text)
    assert not offline_problems(tmp_path)
    (tmp_path / "index.js").write_text(text)
    assert offline_problems(tmp_path)


@pytest.mark.parametrize(
    ("part", "problem"),
    [
        ("{ type: input, attributes: { label: One, and two } }", "and two is not a permitted"),
        ("{ type: input, attributes: { description: x } }", "label is missing"),
        ("{ type: text, attributes: { label: x } }", "unknown type"),
        ("{ type: dropdown, attributes: { label: x } }", "options is missing"),
    ],
)
def test_broken_issue_forms_fail(part: str, problem: str) -> None:
    form = "name: a\ndescription: b\nbody:\n  - "
    assert problem in form_problems(form + part)[0]
    assert not form_problems(form + '{ type: input, attributes: { label: "One, and two" } }')


def test_an_old_version_on_the_stack_page_is_corrected() -> None:
    versions = pinned()
    page = "| `fastapi` 0.1.0 | `gitleaks` 0.1 | `@base-ui/react` 0.1.0 | `node` 1.0 | `left` 1.0 |"
    names = ("fastapi", "gitleaks", "@base-ui/react", "node")
    right = "".join(f"| `{name}` {versions[name]} " for name in names)
    assert corrected(page, versions) == f"{right}| `left` is gone |"
