"""The checks that guard the repository must themselves fail when they should."""

import json
import subprocess
from pathlib import Path

import pytest
import yaml
from check_issue_forms import form_problems
from check_offline import find_problems as offline_problems
from check_pins import (
    compose_problems,
    dockerfile_problems,
    javascript_problems,
    python_problems,
    workflow_problems,
)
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


def test_an_image_may_be_named_when_building_but_has_no_default() -> None:
    assert not dockerfile_problems("ARG APP\nFROM $APP\n")
    assert dockerfile_problems("ARG APP=node:latest\nFROM $APP\n")
    assert dockerfile_problems("FROM $OTHER\n")


@pytest.mark.parametrize("line", ["- uses: actions/checkout@v7", "runs-on: ubuntu-latest"])
def test_unpinned_workflows_fail(line: str) -> None:
    assert workflow_problems(f"    {line}\n")


def test_pinned_workflows_pass() -> None:
    assert not workflow_problems(
        f"  - uses: actions/checkout@{COMMIT} # v7\n  runs-on: ubuntu-24.04\n"
    )


ROOT = Path(__file__).parents[2]


def bash(folder: Path, command: str) -> subprocess.CompletedProcess[str]:
    script = f"set -euo pipefail; source {ROOT}/scripts/documents.sh; {command}"
    command_line = ["/bin/bash", "-c", script]
    return subprocess.run(command_line, cwd=folder, capture_output=True, text=True)  # noqa: S603


@pytest.fixture
def history(tmp_path: Path) -> Path:
    who = "git config user.name a; git config user.email a@example.com"
    bash(tmp_path, f"git init -q; {who}; mkdir docs; echo 1 >code.py; git add .; git commit -qm 1")
    return tmp_path


def commit(folder: Path, command: str) -> bool:
    made = bash(folder, f"{command}; git add -A; git commit -qm x")
    assert made.returncode == 0, made.stderr
    return bash(folder, "only_documents HEAD^1 HEAD").returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        "AGENTS.md",
        "LICENSE",
        "Makefile",
        "backend/README.md",
        "frontend/docs/a.md",
        "licenses/source.txt",
        "scripts/documents.sh",
        ".github/workflows/ci.yml",
    ],
)
def test_anything_but_documents_needs_every_check(history: Path, path: str) -> None:
    write = f"mkdir -p $(dirname {path}) docs; echo 1 >{path}"
    assert not commit(history, write)
    assert not commit(history, f"echo 2 >{path}; echo 2 >docs/a.md")


def test_moving_code_into_the_documents_needs_every_check(history: Path) -> None:
    assert not commit(history, "mkdir -p docs; git mv code.py docs/code.py")


def test_documents_need_no_image_and_staging_looks_past_them(history: Path) -> None:
    code = bash(history, "git rev-parse HEAD").stdout
    assert commit(history, "mkdir -p docs/images; echo 1 >docs/images/a.svg; echo 1 >README.md")
    assert commit(history, "mkdir -p .github/ISSUE_TEMPLATE; echo 1 >.github/ISSUE_TEMPLATE/a.yml")
    assert bash(history, "with_images HEAD").stdout == code
    assert bash(history, f"with_images HEAD {code}").stdout == ""
    assert not commit(history, "echo 2 >code.py")
    newest = bash(history, "git rev-parse HEAD").stdout
    assert bash(history, "with_images HEAD").stdout == newest + code
    assert bash(history, f"with_images HEAD {code}").stdout == newest


def test_if_git_cannot_tell_it_is_not_only_documents(history: Path) -> None:
    assert bash(history, "only_documents missing HEAD").returncode != 0


def test_publishing_skips_the_same_documents() -> None:
    listed = bash(ROOT, "printf '%s\\n' \"${documents[@]}\"").stdout.split()
    workflow = yaml.safe_load((ROOT / ".github/workflows/publish.yml").read_text())
    # YAML reads the word "on" as true.
    assert listed and workflow[True]["push"]["paths-ignore"] == listed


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


def test_a_version_names_the_release_first(history: Path) -> None:
    def version(built_from: str) -> str:
        script = ROOT / "scripts/version.sh"
        return bash(history, f"BUILT_FROM={built_from} {script}").stdout.strip()

    def sha() -> str:
        return bash(history, "git rev-parse HEAD").stdout[:7]

    # An image without the release tags must not be published.
    assert version("main") == ""
    assert version("dev") == f"no release ({sha()}, dev)"
    bash(history, "git tag v2026.12.30.6; git tag another")
    assert version("main") == "v2026.12.30.6"
    assert version("dev") == f"v2026.12.30.6 ({sha()}, dev)"
    commit(history, "echo 2 >code.py")
    assert version("main") == f"v2026.12.30.6 + 1 commit ({sha()})"
    commit(history, "echo 3 >code.py")
    assert version("main") == f"v2026.12.30.6 + 2 commits ({sha()})"
    assert version("dev") == f"v2026.12.30.6 + 2 commits ({sha()}, dev)"
