"""Create demo users and the three sample workflows (idempotent).

    python -m scripts.seed
Passwords come from SEED_ADMIN_PASSWORD / SEED_APPROVER_PASSWORD. If unset, a random password
is generated and printed once for newly created users.
"""

import os
import secrets

from app import samples
from app.config import Settings
from app.container import Container, build_container
from app.worker.dispatch import RecordingDispatcher

USERS = (
    ("admin@flowpilot.example", "admin", "SEED_ADMIN_PASSWORD"),
    ("approver@flowpilot.example", "approver", "SEED_APPROVER_PASSWORD"),
)


def seed(app: Container, env=os.environ, out=print) -> None:
    for email, role, variable in USERS:
        if app.store.first("users", {"email": email}):
            continue
        password = env.get(variable) or secrets.token_urlsafe(14)
        app.auth.create_user(email, password, role)
        out(f"created {role}: {email}" + ("" if env.get(variable) else f"  password: {password}"))
    admin = app.store.first("users", {"email": USERS[0][0]})
    for name in samples.NAMES:
        sample = samples.load(name)
        if app.store.first("workflows", {"name": sample["name"], "deleted_at": None}):
            continue
        workflow, signing = app.workflows.create(admin, sample["name"], sample["definition"], sample["description"])
        app.workflows.set_active(admin, workflow["id"], True)
        out(f"created workflow '{sample['name']}' id={workflow['id']}")
        if app.settings.environment != "production":
            out(f"  webhook path: {workflow['webhook_path']}  signing secret: {signing}")


if __name__ == "__main__":
    seed(build_container(Settings.from_env(), dispatcher=RecordingDispatcher()))
