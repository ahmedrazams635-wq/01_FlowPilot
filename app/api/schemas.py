"""Request bodies."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginBody(Body):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200, repr=False)


class UserCreate(LoginBody):
    role: Literal["admin", "editor", "approver", "viewer"]


class UserUpdate(Body):
    role: Literal["admin", "editor", "approver", "viewer"] | None = None
    is_active: bool | None = None


class WorkflowCreate(Body):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=2000)
    definition: dict[str, Any]


class WorkflowUpdate(Body):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    definition: dict[str, Any] | None = None


class DuplicateBody(Body):
    name: str | None = Field(None, max_length=200)


class ValidateBody(Body):
    definition: dict[str, Any]


class ExecuteBody(Body):
    payload: dict[str, Any] = {}


class EventBody(Body):
    type: str = Field(min_length=1, max_length=100)
    payload: dict[str, Any] = {}
    event_id: str | None = Field(None, max_length=150)


class DecisionBody(Body):
    decision: Literal["approved", "rejected"]
    comment: str = Field("", max_length=2000)


class SecretCreate(Body):
    name: str = Field(max_length=64)
    value: str = Field(max_length=4000, repr=False)
    allowed_hosts: list[str] = Field(min_length=1, max_length=20)
