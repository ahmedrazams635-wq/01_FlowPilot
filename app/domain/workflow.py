"""Workflow definition schema and structural validation."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core import cron
from app.domain.conditions import Clause
from app.domain.templating import PLACEHOLDER
from app.errors import ValidationFailed

MAX_NODES = 100


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- node configurations -------------------------------------------------
class ClassifyConfig(Strict):
    text: str
    labels: list[str] = Field(min_length=2, max_length=30)
    instructions: str = ""
    hints: dict[str, list[str]] = {}  # keywords per label; used in prompts and by the mock provider


class ExtractField(Strict):
    name: str = Field(pattern=r"^[A-Za-z_]\w*$")
    type: Literal["string", "number", "date"] = "string"
    description: str = ""
    aliases: list[str] = []


class ExtractConfig(Strict):
    text: str
    fields: list[ExtractField] = Field(min_length=1, max_length=40)


class GenerateConfig(Strict):
    prompt: str
    system: str = ""
    max_tokens: int = Field(600, ge=1, le=4000)


class SummarizeConfig(Strict):
    text: str
    max_words: int = Field(80, ge=10, le=500)


class ConditionConfig(Strict):
    all: list[Clause] = []
    any: list[Clause] = []

    @model_validator(mode="after")
    def one_group(self):
        if bool(self.all) == bool(self.any):
            raise ValueError("provide exactly one of 'all' or 'any'")
        return self


class HttpConfig(Strict):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    url: str
    headers: dict[str, str] = {}
    body: Any = None


class TransformField(Strict):
    value: Any
    op: Literal["none", "lower", "upper", "trim", "number", "string"] = "none"
    map: dict[str, Any] | None = None
    default: Any = None


class TransformConfig(Strict):
    fields: dict[str, TransformField] = Field(min_length=1)


class FlagRule(Clause):
    message: str


class ValidateConfig(Strict):
    record: Any
    required: list[str] = []
    flags: list[FlagRule] = []  # `left` is usually a template; a matching rule raises the flag


class DelayConfig(Strict):
    seconds: int = Field(ge=0, le=30 * 86400)


class ApprovalConfig(Strict):
    title: str
    details: Any = None
    approver_role: Literal["approver", "editor", "admin"] = "approver"
    expires_in_seconds: int | None = Field(None, ge=60, le=30 * 86400)


class NotificationConfig(Strict):
    channel: Literal["email", "slack", "crm", "queue", "log"] = "log"
    recipient: str
    subject: str = ""
    message: str


NODE_CONFIGS: dict[str, type[BaseModel]] = {
    "ai_classify": ClassifyConfig,
    "ai_extract": ExtractConfig,
    "ai_generate": GenerateConfig,
    "ai_summarize": SummarizeConfig,
    "condition": ConditionConfig,
    "http_request": HttpConfig,
    "transform": TransformConfig,
    "validate": ValidateConfig,
    "delay": DelayConfig,
    "approval": ApprovalConfig,
    "notification": NotificationConfig,
}


# ---- graph ---------------------------------------------------------------
class RetryPolicy(Strict):
    max_attempts: int = Field(1, ge=1, le=10)
    backoff_seconds: float = Field(0, ge=0, le=3600)


class Node(Strict):
    id: str = Field(pattern=r"^[A-Za-z][\w\-]{0,63}$")
    type: str
    name: str = ""
    config: dict[str, Any] = {}
    retry: RetryPolicy = RetryPolicy()
    timeout_seconds: float = Field(30, gt=0, le=300)
    position: dict[str, float] | None = None  # for the visual editor


class Edge(Strict):
    source: str
    target: str
    branch: str | None = None


class Trigger(Strict):
    type: Literal["manual", "webhook", "schedule", "event"]
    event_type: str | None = None
    cron: str | None = None
    interval_seconds: int | None = Field(None, ge=60)
    payload: dict[str, Any] = {}

    @model_validator(mode="after")
    def consistent(self):
        if self.type == "event" and not self.event_type:
            raise ValueError("event trigger requires event_type")
        if self.type == "schedule":
            if bool(self.cron) == bool(self.interval_seconds):
                raise ValueError("schedule trigger requires exactly one of cron or interval_seconds")
            if self.cron:
                cron.parse(self.cron)
        return self


class Definition(Strict):
    nodes: list[Node] = Field(min_length=1, max_length=MAX_NODES)
    edges: list[Edge] = []
    triggers: list[Trigger] = [Trigger(type="manual")]

    def node(self, node_id: str) -> Node:
        return next(n for n in self.nodes if n.id == node_id)

    def incoming(self, node_id: str) -> list[Edge]:
        return [e for e in self.edges if e.target == node_id]


def topological_order(definition: Definition) -> list[str]:
    """Dependency order, stable with respect to the node list. Raises on cycles."""
    pending = {n.id: sum(1 for e in definition.edges if e.target == n.id) for n in definition.nodes}
    order: list[str] = []
    while pending:
        ready = next((node_id for node_id, count in pending.items() if count == 0), None)
        if ready is None:
            raise ValidationFailed("Workflow contains a cycle", [f"cycle involves: {', '.join(sorted(pending))}"])
        del pending[ready]
        order.append(ready)
        for edge in definition.edges:
            if edge.source == ready and edge.target in pending:
                pending[edge.target] -= 1
    return order


def _references(value: Any):
    if isinstance(value, dict):
        for item in value.values():
            yield from _references(item)
    elif isinstance(value, list):
        for item in value:
            yield from _references(item)
    elif isinstance(value, str):
        for match in PLACEHOLDER.finditer(value):
            yield match.group(1)


def parse_definition(raw: dict) -> Definition:
    """Validate a raw definition, collecting readable problems."""
    try:
        definition = Definition.model_validate(raw)
    except ValidationError as exc:
        problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        raise ValidationFailed("Invalid workflow definition", problems) from exc

    problems: list[str] = []
    ids = [n.id for n in definition.nodes]
    problems += [f"duplicate node id '{i}'" for i in sorted({i for i in ids if ids.count(i) > 1})]
    types = {n.id: n.type for n in definition.nodes}

    for node in definition.nodes:
        model = NODE_CONFIGS.get(node.type)
        if model is None:
            problems.append(f"node '{node.id}': unknown type '{node.type}'")
            continue
        try:
            model.model_validate(node.config)
        except ValidationError as exc:
            problems += [
                f"node '{node.id}': {'.'.join(map(str, e['loc'])) or 'config'}: {e['msg']}" for e in exc.errors()
            ]

    seen: set[tuple] = set()
    for edge in definition.edges:
        if edge.source not in types or edge.target not in types:
            problems.append(f"edge {edge.source}->{edge.target} references an unknown node")
            continue
        if types[edge.source] == "approval" and edge.branch is None:
            edge.branch = "approved"
        allowed = {"condition": {"true", "false"}, "approval": {"approved", "rejected"}}.get(types[edge.source], {None})
        if edge.branch not in allowed:
            expected = "/".join(sorted(a for a in allowed if a)) or "no branch label"
            problems.append(f"edge {edge.source}->{edge.target}: expected {expected}")
        key = (edge.source, edge.target, edge.branch)
        if key in seen:
            problems.append(f"duplicate edge {edge.source}->{edge.target}")
        seen.add(key)

    if problems:
        raise ValidationFailed("Invalid workflow definition", problems)
    order = topological_order(definition)

    # A step may only read outputs of steps that are upstream of it.
    ancestors: dict[str, set[str]] = {}
    for node_id in order:
        ancestors[node_id] = set()
        for edge in definition.incoming(node_id):
            ancestors[node_id] |= {edge.source} | ancestors[edge.source]
    for node in definition.nodes:
        for path in _references(node.config):
            parts = path.split(".")
            if parts[0] == "secrets":
                if node.type != "http_request" or any(
                    path in _references(v) for k, v in node.config.items() if k != "headers"
                ):
                    problems.append(f"node '{node.id}': secrets may only be used in HTTP headers")
            elif parts[0] == "nodes":
                if len(parts) < 2 or parts[1] not in ancestors[node.id]:
                    problems.append(f"node '{node.id}': '{path}' does not refer to an upstream node")
            elif parts[0] not in ("trigger", "execution"):
                problems.append(f"node '{node.id}': unknown template root '{parts[0]}'")
    if problems:
        raise ValidationFailed("Invalid workflow definition", problems)
    return definition
