"""Check third-party licenses, and write the notices and the npm half of the SBOM.

licenses.py check                      every installed Python and npm package
licenses.py notices BUNDLE OUT         text for what ships (run with the release Python)
licenses.py sbom BUNDLE SBOM           add the bundled npm packages to Syft's SPDX file

BUNDLE is Vite's list of the packages that ended up in the page.
"""

import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterator
from importlib.metadata import Distribution, distributions
from pathlib import Path
from typing import Any

POLICY_DIR = Path(__file__).resolve().parent.parent / "licenses"
Policy = dict[str, Any]


def load_policy() -> Policy:
    return tomllib.loads((POLICY_DIR / "policy.toml").read_text())


def permitted(expression: str, allowed: set[str]) -> bool:
    """OR needs one allowed license, AND needs all. AND binds tighter."""
    tokens = re.findall(r"[()]|[^\s()]+", expression)

    def either() -> bool:
        result = both()
        while tokens and tokens[0].upper() == "OR":
            tokens.pop(0)
            result = both() or result
        return result

    def both() -> bool:
        result = single()
        while tokens and tokens[0].upper() == "AND":
            tokens.pop(0)
            result = single() and result
        return result

    def single() -> bool:
        if not tokens:
            return False
        word = tokens.pop(0)
        if word != "(":
            return word in allowed
        result = either()
        return bool(tokens) and tokens.pop(0) == ")" and result

    return either() and not tokens


def problem(name: str, license_: str, policy: Policy) -> str | None:
    license_ = policy["reviewed"].get(name, license_)
    license_ = policy["aliases"].get(license_, license_)
    allowed = set(policy["allowed"])
    if exception := policy["exceptions"].get(name):
        allowed.update(exception["license"].split(" AND "))
    if permitted(license_, allowed):
        return None
    return f"{name}: license not allowed: {license_ or 'unknown'}"


def python_license(package: Distribution, policy: Policy) -> str:
    info = package.metadata
    if expression := info.get("License-Expression"):
        return expression
    names = [
        value.split(" :: ")[-1]
        for value in info.get_all("Classifier") or []
        if value.startswith("License :: ") and value != "License :: OSI Approved"
    ]
    names = [policy["aliases"].get(name, name) for name in names]
    field = (info.get("License") or "").strip().splitlines()
    declared = policy["aliases"].get(field[0], field[0]) if field else ""
    # Prefer the short field when it is a standard expression, then the classifiers.
    if permitted(declared, set(policy["allowed"])) or not names:
        return declared
    return " AND ".join(names)


def python_packages(policy: Policy) -> Iterator[tuple[str, str, str, Distribution]]:
    for package in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = package.metadata["Name"]
        license_ = policy["reviewed"].get(name) or python_license(package, policy)
        yield name, package.version, license_, package


def npm_licenses(frontend: Path) -> list[tuple[str, str]]:
    command = ["pnpm", "licenses", "list", "--json"]
    output = subprocess.run(command, cwd=frontend, check=True, capture_output=True).stdout  # noqa: S603
    return [(p["name"], license_) for license_, ps in json.loads(output).items() for p in ps]


def check() -> list[str]:
    policy = load_policy()
    found = [(name, license_) for name, _, license_, _ in python_packages(policy)]
    npm = npm_licenses(Path("/opt/frontend"))
    if not found or not npm:
        return ["No packages were found, so nothing was checked"]
    return [p for name, license_ in found + npm if (p := problem(name, license_, policy))]


def python_text(package: Distribution) -> str:
    texts = [
        Path(str(file.locate())).read_text(errors="replace").strip()
        for file in package.files or []
        if re.match(r"(licen[sc]e|copying|notice)", file.name, re.I) and file.suffix != ".py"
    ]
    return "\n\n".join(texts)


def notices(bundle: list[dict[str, str]], policy: Policy) -> str:
    shipped = [(n, v, lic, python_text(p)) for n, v, lic, p in python_packages(policy)]
    # `make check` sees the test container. This sees what the image really holds.
    if denied := [found for n, _, lic, _ in shipped if (found := problem(n, lic, policy))]:
        raise SystemExit("\n".join(denied))
    shipped += [(p["name"], p["version"], p["identifier"], p.get("text") or "") for p in bundle]
    parts = [(POLICY_DIR / "source.txt").read_text()]
    missing: list[str] = []
    for name, version, license_, text in shipped:
        if not text and name in policy["texts"]:
            text = (POLICY_DIR / policy["texts"][name]).read_text().strip()
        if not text:
            missing.append(name)
        for inside in policy["inside"].get(name, []):
            text += f"\n\n{'-' * 80}\n{(POLICY_DIR / inside).read_text().strip()}"
        parts.append(f"{'=' * 80}\n{name} {version}\nLicense: {license_}\n\n{text}\n")
    if missing:
        raise SystemExit(f"No license text for: {', '.join(missing)}. See licenses/policy.toml")
    # Some packages carry only Apache's short header, so the full text goes in once.
    apache = (POLICY_DIR / "Apache-2.0.txt").read_text().strip()
    return "\n".join([*parts, f"{'=' * 80}\nFull text of the Apache License 2.0\n\n{apache}\n"])


def add_bundle(sbom: dict[str, Any], bundle: list[dict[str, str]]) -> dict[str, Any]:
    for number, package in enumerate(bundle):
        identifier = f"SPDXRef-Bundled-npm-{number}"
        name, version = package["name"], package["version"]
        purl = f"pkg:npm/{name.replace('@', '%40')}@{version}"
        sbom["packages"].append(
            {
                "SPDXID": identifier,
                "name": name,
                "versionInfo": version,
                "downloadLocation": "NOASSERTION",
                "licenseDeclared": package["identifier"],
                "licenseConcluded": "NOASSERTION",
                "copyrightText": "NOASSERTION",
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": purl,
                    }
                ],
            }
        )
        sbom["relationships"].append(
            {
                "spdxElementId": "SPDXRef-DOCUMENT",
                "relationshipType": "DESCRIBES",
                "relatedSpdxElement": identifier,
            }
        )
    return sbom


def main(arguments: list[str]) -> int:
    match arguments:
        case ["check"]:
            found = check()
            print("\n".join(found) or "Every license is allowed.")
            return bool(found)
        case ["notices", bundle, out]:
            Path(out).write_text(notices(json.loads(Path(bundle).read_text()), load_policy()))
        case ["sbom", bundle, sbom]:
            data = json.loads(Path(sbom).read_text())
            Path(sbom).write_text(
                json.dumps(add_bundle(data, json.loads(Path(bundle).read_text())))
            )
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
