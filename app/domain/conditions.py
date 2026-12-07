"""Structured condition evaluation (no eval)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

OPERATORS = ("eq", "ne", "gt", "gte", "lt", "lte", "contains", "not_contains", "in", "exists", "empty")


class Clause(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left: Any
    op: str
    right: Any = None

    @model_validator(mode="after")
    def known_operator(self):
        if self.op not in OPERATORS:
            raise ValueError(f"unknown operator '{self.op}'; expected one of {', '.join(OPERATORS)}")
        return self


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, (str, list, dict)) and len(value) == 0)


def evaluate_clause(left: Any, op: str, right: Any) -> bool:
    if op == "exists":
        return left is not None
    if op == "empty":
        return _is_empty(left)
    if op in ("gt", "gte", "lt", "lte"):
        a, b = _number(left), _number(right)
        if a is None or b is None:
            return False
        return {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[op]
    if op in ("eq", "ne"):
        if isinstance(left, str) and isinstance(right, str):
            equal = left.strip().lower() == right.strip().lower()
        else:
            equal = left == right
        return equal if op == "eq" else not equal
    if op in ("contains", "not_contains"):
        if isinstance(left, str):
            found = str(right).lower() in left.lower()
        else:
            found = isinstance(left, (list, dict)) and right in left
        return found if op == "contains" else not found
    if op == "in":
        return isinstance(right, list) and left in right
    raise ValueError(f"unknown operator {op}")
