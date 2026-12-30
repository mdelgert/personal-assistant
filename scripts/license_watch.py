"""Ask GitHub and Hugging Face whether the licenses in licenses/policy.toml are still the same.

Needs the network, so it runs every week and not in `make check`. A label that changed is a reason
to read the new terms. What is already pinned keeps the license it came with.
"""

import json
import os
import sys
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

POLICY = Path(__file__).resolve().parent.parent / "licenses" / "policy.toml"


def ask(url: str, token: str = "") -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "license-watch"})  # noqa: S310
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=20) as answer:  # noqa: S310
        return json.load(answer)


def github(name: str) -> str:
    found = ask(f"https://api.github.com/repos/{name}", os.environ.get("GH_TOKEN", ""))
    return (found["license"] or {}).get("spdx_id") or "none"


def huggingface(name: str) -> str:
    tags: list[str] = ask(f"https://huggingface.co/api/models/{name}")["tags"]
    return next((tag[8:] for tag in tags if tag.startswith("license:")), "none")


def main() -> int:
    watched = tomllib.loads(POLICY.read_text())["watch"]
    failed = 0
    for site, now in ("github", github), ("huggingface", huggingface):
        for name, expected in watched[site].items():
            try:
                found = now(name)
            except OSError as error:
                found = f"no answer ({error})"
            same = found == expected
            failed += not same
            print(
                "ok     " if same else "CHANGED", name, found if same else f"{expected} -> {found}"
            )
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
