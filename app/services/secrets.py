"""Encrypted secrets. Values are write-only through the API and bound to destination hosts."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from app.errors import Conflict, NodeError, NotFound, ValidationFailed
from app.services.auth import require
from app.store.base import DuplicateRecord


class SecretService:
    def __init__(self, store, clock, box, audit):
        self.store, self.clock, self.box, self.audit = store, clock, box, audit

    @staticmethod
    def public(record: dict) -> dict:
        return {k: record[k] for k in ("id", "name", "allowed_hosts", "created_at")}

    def create(self, actor, name: str, value: str, allowed_hosts: list[str]) -> dict:
        require(actor, "secret:manage")
        if not re.fullmatch(r"[A-Za-z_]\w{0,63}", name):
            raise ValidationFailed("Secret names use letters, digits and underscores")
        if not value or not allowed_hosts:
            raise ValidationFailed("A value and at least one allowed host are required")
        try:
            record = self.store.insert(
                "secrets",
                {
                    "name": name,
                    "value_encrypted": self.box.encrypt(value),
                    "allowed_hosts": [h.strip().lower() for h in allowed_hosts],
                    "created_by": actor["id"],
                    "created_at": self.clock.now(),
                },
            )
        except DuplicateRecord as exc:
            raise Conflict("A secret with this name already exists") from exc
        self.audit(actor, "secret.created", "secret", record["id"], {"name": name})
        return self.public(record)

    def list(self, actor) -> list[dict]:
        require(actor, "secret:manage")
        return [self.public(r) for r in self.store.find("secrets")]

    def delete(self, actor, secret_id: str) -> None:
        require(actor, "secret:manage")
        if self.store.get("secrets", secret_id) is None:
            raise NotFound("Secret not found")
        self.store.delete("secrets", secret_id)
        self.audit(actor, "secret.deleted", "secret", secret_id, None)

    def resolve(self, name: str, target_url: str) -> str:
        record = self.store.first("secrets", {"name": name})
        if record is None:
            raise NodeError(f"Secret '{name}' does not exist")
        parts = urlsplit(target_url)
        host = (parts.hostname or "").lower()
        if host not in record["allowed_hosts"]:
            raise NodeError(f"Secret '{name}' is not allowed for host '{host}'")
        if parts.scheme != "https" and host not in ("localhost", "127.0.0.1"):
            raise NodeError("Secrets are only sent over https")
        return self.box.decrypt(record["value_encrypted"])
