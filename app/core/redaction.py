"""Remove credentials from anything that is logged or returned by the API."""

import re
from typing import Any

_SENSITIVE_KEY = re.compile(
    r"(password|passwd|secret|authorization|cookie|api[-_]?key|access[-_]?token|refresh[-_]?token|^token$)",
    re.IGNORECASE,
)
_SENSITIVE_VALUE = re.compile(r"(Bearer\s+[A-Za-z0-9._~+/=-]{8,}|sk-[A-Za-z0-9_-]{8,})")
MASK = "***"


def redact(value: Any, known_secrets: tuple[str, ...] = ()) -> Any:
    if isinstance(value, dict):
        return {k: MASK if _SENSITIVE_KEY.search(str(k)) else redact(v, known_secrets) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, known_secrets) for v in value]
    if isinstance(value, str):
        for secret in known_secrets:
            if secret:
                value = value.replace(secret, MASK)
        return _SENSITIVE_VALUE.sub(MASK, value)
    return value
