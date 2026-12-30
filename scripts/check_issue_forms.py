"""Check the issue forms against GitHub's rules. GitHub only reports a broken form on its website.

https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-githubs-form-schema
"""

import sys
from pathlib import Path
from typing import Any

import yaml

FORM = {"name", "description", "body", "assignees", "labels", "title", "type", "projects"}
TEXT = {"label", "description", "placeholder", "value"}
ATTRIBUTES = {
    "markdown": {"value"},
    "input": TEXT,
    "textarea": TEXT | {"render"},
    "dropdown": {"label", "description", "multiple", "options", "default"},
    "checkboxes": {"label", "description", "options"},
    "upload": {"label", "description"},
}
NEEDS = {
    "markdown": {"value"},
    "dropdown": {"label", "options"},
    "checkboxes": {"label", "options"},
}


def form_problems(text: str) -> list[str]:
    try:
        form: Any = yaml.safe_load(text)
    except yaml.YAMLError as error:
        return [f"not YAML: {error}"]
    if not isinstance(form, dict):
        return ["not a form"]
    problems = keys("the form", form, FORM, {"name", "description", "body"})
    seen: set[str] = set()
    for number, part in enumerate(form.get("body") or []):
        where = f"body[{number}]"
        kind = part.get("type")
        if kind not in ATTRIBUTES:
            problems.append(f"{where}: unknown type {kind}")
            continue
        problems += keys(where, part, {"type", "id", "attributes", "validations"}, {"attributes"})
        attributes = part.get("attributes") or {}
        problems += keys(where, attributes, ATTRIBUTES[kind], NEEDS.get(kind, {"label"}))
        problems += keys(where, part.get("validations") or {}, {"required", "accept"}, set())
        name = part.get("id")
        if name in seen:
            problems.append(f"{where}: the id {name} is used twice")
        if name:
            seen.add(name)
    return problems


def keys(where: str, found: dict[str, Any], allowed: set[str], needed: set[str]) -> list[str]:
    extra = [f"{where}: {key} is not a permitted attribute" for key in found if key not in allowed]
    return extra + [f"{where}: {key} is missing" for key in sorted(needed) if not found.get(key)]


def main() -> int:
    forms = [p for p in Path(".github/ISSUE_TEMPLATE").glob("*.yml") if p.name != "config.yml"]
    problems = [f"{p.name}: {found}" for p in forms for found in form_problems(p.read_text())]
    print("\n".join(problems) or f"{len(forms)} issue forms are valid.")
    return bool(problems) or not forms


if __name__ == "__main__":
    sys.exit(main())
