"""Offline demonstration of the three sample workflows.

Uses the in-memory store, the local orchestrator and the MOCK LLM provider: no database, broker,
network or paid API. Run with:  python -m scripts.demo
"""

from cryptography.fernet import Fernet

from app import samples
from app.config import Settings
from app.container import build_container
from app.store.memory import MemoryStore


def main() -> None:
    settings = Settings(
        secret_key="demo-only-" + "x" * 32,
        encryption_key=Fernet.generate_key().decode(),
        execution_mode="inline",
        orchestrator="local",
        llm_provider="mock",
    )
    app = build_container(settings, MemoryStore())
    admin = app.auth.create_user("demo@example.com", Fernet.generate_key().decode(), "admin")
    print("LLM provider: MOCK (deterministic heuristics, no real model is used)\n")
    for name in samples.NAMES:
        sample = samples.load(name)
        workflow, _ = app.workflows.create(admin, sample["name"], sample["definition"], sample["description"])
        run, _ = app.executions.run_manual(admin, workflow["id"], sample["example_payload"])
        run = app.executions.get(admin, run["id"])
        print(f"== {sample['name']}: {run['status']}")
        for approval in app.approvals.list(admin):
            print(f"   approval requested: {approval['title']}")
            if approval["details"].get("flags"):
                print(f"   flags: {approval['details']['flags']}")
            app.approvals.decide(admin, approval["id"], "approved", "demo approval")
            run = app.executions.get(admin, run["id"])
            print(f"   after approval: {run['status']}")
        for step in run["steps"]:
            print(f"   - {step['node_id']}: {step['status']}")
        for note in app.store.find("notifications", {"execution_id": run["id"]}):
            state = "delivered" if note["delivered"] else "recorded only, not delivered"
            print(f"   -> {note['channel']}:{note['recipient']} ({state})")


if __name__ == "__main__":
    main()
