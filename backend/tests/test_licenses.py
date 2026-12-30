from typing import Any

import pytest
from licenses import add_bundle, load_policy, notices, permitted, problem

POLICY = load_policy()


@pytest.mark.parametrize(
    "license_",
    [
        "GPL-2.0-only",
        "AGPL-3.0-only",
        "SSPL-1.0",
        "BUSL-1.1",
        "CC-BY-NC-4.0",
        "LicenseRef-Proprietary",
        "CNRI-Python",
        "",
        "Custom",
        "MIT AND GPL-2.0-only",
        "(MIT OR ISC",
    ],
)
def test_other_licenses_fail(license_: str) -> None:
    assert problem("example", license_, POLICY)


@pytest.mark.parametrize(
    "license_",
    [
        "MIT",
        "GPL-3.0-or-later",
        "BSD-3-Clause AND LGPL-2.1-or-later",
        "MPL-2.0",
        "GPL-2.0-only OR MIT",
        "(AFL-2.1 OR BSD-3-Clause)",
    ],
)
def test_allowed_licenses_pass(license_: str) -> None:
    assert problem("example", license_, POLICY) is None


def test_and_binds_tighter_than_or() -> None:
    assert permitted("GPL AND GPL OR MIT", {"MIT"})
    assert not permitted("GPL AND (GPL OR MIT)", {"MIT"})


def test_exception_covers_only_the_named_package_and_license() -> None:
    assert problem("regex", "Apache-2.0 AND CNRI-Python", POLICY) is None
    assert problem("regex", "GPL-2.0-only", POLICY)


def test_the_gpu_brings_only_what_was_accepted_by_name() -> None:
    nvidia = "LicenseRef-NVIDIA-Proprietary"
    assert problem("nvidia-cublas-cu12", nvidia, POLICY) is None
    assert problem("ctranslate2", "", POLICY) is None
    assert problem("nvidia-other", nvidia, POLICY)


def test_shipped_package_without_a_license_text_fails() -> None:
    package = {"name": "example", "version": "1.0", "identifier": "MIT"}
    with pytest.raises(SystemExit, match="example"):
        notices([package], POLICY)


def test_bundled_packages_join_the_sbom() -> None:
    sbom: dict[str, Any] = {"packages": [], "relationships": []}
    add_bundle(sbom, [{"name": "@a/b", "version": "1.0", "identifier": "MIT"}])
    reference = sbom["packages"][0]["externalRefs"][0]["referenceLocator"]
    assert reference == "pkg:npm/%40a/b@1.0"
