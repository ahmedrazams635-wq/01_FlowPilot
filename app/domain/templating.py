"""Safe `{{ path.to.value }}` templates. Pure lookups: no expressions, no code execution.

`{{ a.b }}` fails if missing; `{{ a.b? }}` yields null/empty instead. A string consisting of a
single placeholder keeps the value's type. Substituted values are never re-scanned.
"""

import json
import re
from collections.abc import Callable
from typing import Any

from app.errors import NodeError

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z_][\w.\-]*)(\?)?\s*\}\}")
_MISSING = object()


def lookup(context: Any, path: str) -> Any:
    current = context
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return _MISSING
    return current


def render(value: Any, context: dict, secret: Callable[[str], str] | None = None) -> Any:
    if isinstance(value, dict):
        return {k: render(v, context, secret) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, context, secret) for v in value]
    if not isinstance(value, str):
        return value

    def resolve(match: re.Match) -> Any:
        path, optional = match.group(1), match.group(2)
        if path.startswith("secrets."):
            if secret is None:
                raise NodeError("Secrets can only be referenced in HTTP request headers")
            return secret(path.removeprefix("secrets."))
        found = lookup(context, path)
        if found is _MISSING:
            if optional:
                return None
            raise NodeError(f"Template value '{path}' is not available")
        return found

    whole = PLACEHOLDER.fullmatch(value)
    if whole:
        return resolve(whole)

    def as_text(match: re.Match) -> str:
        found = resolve(match)
        if found is None:
            return ""
        return json.dumps(found) if isinstance(found, (dict, list, bool)) else str(found)

    return PLACEHOLDER.sub(as_text, value)
