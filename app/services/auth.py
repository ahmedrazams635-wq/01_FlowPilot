"""Users, login and role-based authorization."""

import re
from datetime import timedelta

from app.core.security import create_token, decode_token, hash_password, verify_password
from app.errors import AuthError, Conflict, Forbidden, NotFound, RateLimited, ValidationFailed
from app.store.base import DuplicateRecord

ROLES = ("admin", "editor", "approver", "viewer")
PERMISSIONS = {
    "workflow:read": {"admin", "editor", "approver", "viewer"},
    "workflow:write": {"admin", "editor"},
    "execution:read": {"admin", "editor", "approver", "viewer"},
    "execution:run": {"admin", "editor"},
    "approval:decide": {"admin", "editor", "approver"},
    "secret:manage": {"admin"},
    "user:manage": {"admin"},
    "audit:read": {"admin"},
}
MAX_FAILURES, LOCK_MINUTES = 5, 15
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def require(user: dict, permission: str) -> None:
    if user["role"] not in PERMISSIONS[permission]:
        raise Forbidden(f"Role '{user['role']}' lacks permission '{permission}'")


def public_user(user: dict) -> dict:
    return {k: user[k] for k in ("id", "email", "role", "is_active", "created_at")}


class AuthService:
    def __init__(self, store, clock, settings, audit):
        self.store, self.clock, self.settings, self.audit = store, clock, settings, audit
        self._failures: dict[str, list] = {}  # per-process throttle

    def create_user(self, email: str, password: str, role: str, actor: dict | None = None) -> dict:
        if actor is not None:
            require(actor, "user:manage")
        email = email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValidationFailed("Invalid email address")
        if len(password) < 10:
            raise ValidationFailed("Password must be at least 10 characters")
        if role not in ROLES:
            raise ValidationFailed(f"Role must be one of {', '.join(ROLES)}")
        try:
            user = self.store.insert(
                "users",
                {
                    "email": email,
                    "password_hash": hash_password(password),
                    "role": role,
                    "created_at": self.clock.now(),
                },
            )
        except DuplicateRecord as exc:
            raise Conflict("A user with this email already exists") from exc
        self.audit(actor, "user.created", "user", user["id"], {"role": role})
        return user

    def set_user(self, actor: dict, user_id: str, role: str | None = None, is_active: bool | None = None) -> dict:
        require(actor, "user:manage")
        if self.store.get("users", user_id) is None:
            raise NotFound("User not found")
        if user_id == actor["id"]:
            raise Conflict("Administrators cannot change their own role or status")
        changes: dict = {}
        if role is not None:
            if role not in ROLES:
                raise ValidationFailed(f"Role must be one of {', '.join(ROLES)}")
            changes["role"] = role
        if is_active is not None:
            changes["is_active"] = is_active
        if changes:
            self.store.update("users", user_id, changes)
            self.audit(actor, "user.updated", "user", user_id, changes)
        return self.store.get("users", user_id)

    def login(self, email: str, password: str) -> str:
        email, now = email.strip().lower(), self.clock.now()
        recent = [t for t in self._failures.get(email, []) if t > now - timedelta(minutes=LOCK_MINUTES)]
        if len(recent) >= MAX_FAILURES:
            raise RateLimited("Too many failed logins; try again later")
        user = self.store.first("users", {"email": email})
        valid = verify_password(password, user["password_hash"] if user else _DUMMY_HASH)
        if not (user and valid and user["is_active"]):
            if len(self._failures) > 10_000:
                self._failures.clear()
            self._failures[email] = [*recent, now]
            raise AuthError("Invalid email or password")
        self._failures.pop(email, None)
        return create_token(self.settings.secret_key, user["id"], now, self.settings.token_ttl_seconds)

    def authenticate(self, token: str) -> dict:
        user = self.store.get("users", decode_token(self.settings.secret_key, token))
        if user is None or not user["is_active"]:
            raise AuthError("User is not active")
        return user
