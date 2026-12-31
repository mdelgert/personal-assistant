from pathlib import Path

import pytest
from check_published import APP, PUBLISHER, find_problems, permission_problems, push_problems

ROOT = Path(__file__).parents[2]
WORKFLOW = PUBLISHER[0]


def test_this_repository_publishes_only_the_app() -> None:
    assert find_problems(ROOT) == []
    # The check still sees the real pushes, so it isn't passing because it finds nothing.
    text = (ROOT / WORKFLOW).read_text()
    assert len(push_problems("scripts/other.sh", text)) == 2


@pytest.mark.parametrize("tag", ["latest", "v2026.12.30.6", "0" * 40, "${{ github.sha }}"])
def test_the_app_may_be_published(tag: str) -> None:
    assert not push_problems(WORKFLOW, f"IMAGE: {APP}:{tag}\nrun: docker push $IMAGE")
    assert push_problems("scripts/deploy.sh", f"docker push {APP}:{tag}")


@pytest.mark.parametrize(
    "line",
    [
        f"docker push {APP}-test:0123456789abcdef",
        f"docker push {APP}-test:cache",
        f"docker push {APP}:cache",
        f"docker push {APP}:{'0' * 40}-gpu",
        f"docker push {APP}:gpu",
        f"docker push {APP}-mcp-demo:latest",
        f"docker push {APP}",
        "docker push docker.io/someone/personal-assistant:latest",
        'docker push "$image"',
        "docker image push --all-tags something",
        "podman push something",
        f"docker build --push -t {APP}:latest .",
        f"docker buildx build \\\n  --push -t {APP}:latest .",
        f"docker buildx build --cache-to type=registry,ref={APP}:cache .",
        "docker buildx build --output type=image,push=true .",
        "docker buildx imagetools create -t a b",
        "docker compose -f compose.mcp-demo.yaml push",
        "push: true",
        "push: ${{ github.ref == 'refs/heads/main' }}",
        "skopeo copy docker://a docker://b",
        "oras push ghcr.io/a/b:1 file",
        "pnpm publish",
    ],
)
def test_anything_else_may_not(line: str) -> None:
    assert push_problems(WORKFLOW, line)


def test_the_name_of_the_app_cannot_be_given_to_something_else() -> None:
    lines = f"IMAGE: {APP}:latest\nrun: |\n  IMAGE=other\n  docker push $IMAGE"
    assert push_problems(WORKFLOW, lines)


def test_ordinary_lines_pass() -> None:
    lines = "on:\n  push:\n    branches: [main]\ngit push\ndocker pull a\n# docker push a\n"
    lines += "docker buildx build --load --cache-from type=gha .\n"
    assert not push_problems(WORKFLOW, lines)


@pytest.mark.parametrize(
    "text",
    [
        "jobs: {}",
        "permissions: write-all\njobs: {}",
        "permissions: {packages: write}\njobs: {}",
        "permissions: {}\njobs: {test-container: {permissions: {packages: write}}}",
        "permissions: {}\njobs: {test-container: {permissions: write-all}}",
    ],
)
def test_only_the_publishing_job_may_write_packages(text: str) -> None:
    assert permission_problems(WORKFLOW, text)


def test_the_publishing_job_may_write_packages_only_there() -> None:
    text = "permissions: {}\njobs: {app: {permissions: {packages: write}}}"
    assert not permission_problems(WORKFLOW, text)
    assert permission_problems(".github/workflows/ci.yml", text)
