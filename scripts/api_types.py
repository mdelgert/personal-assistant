"""The front end's types for the API, made from the backend. Use `make api-types`.

The usual generator, openapi-typescript, doesn't support the TypeScript version used here.
This covers only what the API uses, and stops on anything else.
"""

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from personal_assistant.api import create_app
from personal_assistant.settings import Settings

TARGET = Path(__file__).parent.parent / "frontend/src/api-types.ts"
SIMPLE = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean"}


def type_of(schema: dict[str, Any]) -> str:
    match schema:
        case {"$ref": ref}:
            return ref.rsplit("/", 1)[1]
        case {"anyOf": options}:
            return " | ".join(type_of(option) for option in options)
        case {"enum": values}:
            return " | ".join(json.dumps(value) for value in values)
        case {"type": "null"}:
            return "null"
        case {"type": "array", "items": items}:
            return f"Array<{type_of(items)}>"
        case {"type": "object", "additionalProperties": _}:
            return "Record<string, unknown>"
        case {"type": kind} if kind in SIMPLE:
            return SIMPLE[kind]
    raise SystemExit(f"api_types.py can't convert {schema}")


def generate() -> str:
    with tempfile.TemporaryDirectory() as folder:
        api = create_app(Settings(data_dir=Path(folder))).openapi()
    lines = ["// Made by `make api-types` from the backend. Don't edit it."]
    for name, schema in sorted(api["components"]["schemas"].items()):
        # FastAPI's own description of a refused request, which the front end doesn't read.
        if name in {"HTTPValidationError", "ValidationError"}:
            continue
        if "properties" not in schema:
            lines += ["", f"export type {name} = {type_of(schema)};"]
            continue
        lines += ["", f"export type {name} = {{"]
        required = schema.get("required", [])
        for field, value in schema["properties"].items():
            lines.append(f"  {field}{'' if field in required else '?'}: {type_of(value)};")
        lines.append("};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if sys.argv[1:] == ["write"]:
        TARGET.write_text(generate())
    elif not TARGET.exists() or TARGET.read_text() != generate():
        raise SystemExit("frontend/src/api-types.ts is out of date. Run `make api-types`.")
