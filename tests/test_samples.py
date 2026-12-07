import pytest

from app import samples
from scripts.seed import seed
from tests.conftest import make_app, statuses


def start(app, users, name, payload=None):
    sample = samples.load(name)
    workflow, _ = app.workflows.create(users["editor"], sample["name"], sample["definition"])
    execution, _ = app.executions.run_manual(users["editor"], workflow["id"], payload or sample["example_payload"])
    return app.executions.get(users["editor"], execution["id"])


@pytest.mark.parametrize(
    "message, destination",
    [
        ("Please send enterprise pricing", "sales-pipeline"),
        ("I found a bug, need help", "triage-medium"),
        ("Hello there", "triage-low"),
    ],
)
def test_lead_routing(message, destination):
    app, users, _ = make_app()
    result = start(app, users, "lead_processing", {"email": "a@b.co", "message": message})
    assert result["status"] == "succeeded"
    assert [n["recipient"] for n in app.store.find("notifications")] == [destination]


def test_email_waits_for_approval_before_sending():
    app, users, _ = make_app()
    result = start(app, users, "customer_email")
    assert result["status"] == "awaiting_approval" and app.store.find("notifications") == []
    approval = app.approvals.list(users["approver"])[0]
    assert approval["details"]["category"] == "billing" and "[MOCK" in approval["details"]["draft"]
    app.approvals.decide(users["approver"], approval["id"], "approved")
    sent = app.store.find("notifications")[0]
    assert sent["channel"] == "email" and sent["delivered"] is False


def test_suspicious_invoice_needs_review():
    app, users, _ = make_app()
    assert start(app, users, "invoice_review")["status"] == "awaiting_approval"
    assert len(app.approvals.list(users["approver"])[0]["details"]["flags"]) == 3


def test_incomplete_invoice_is_flagged():
    app, users, _ = make_app()
    start(app, users, "invoice_review", {"document": "Vendor: X\nPO Number: 5"})
    missing = app.approvals.list(users["approver"])[0]["details"]["missing"]
    assert missing == ["invoice_number", "invoice_date", "total_amount"]


def test_clean_invoice_passes_automatically():
    app, users, _ = make_app()
    result = start(
        app,
        users,
        "invoice_review",
        {"document": "Invoice Number: 1\nVendor: X\nInvoice Date: 2026-01-02\nTotal Amount: 50\nPO Number: P1"},
    )
    assert result["status"] == "succeeded" and statuses(result)["approve"] == "skipped"


def test_seed_is_idempotent():
    app, _, _ = make_app()
    output = []
    seed(app, env={}, out=output.append)
    seed(app, env={}, out=output.append)
    assert len(app.store.find("workflows")) == 3 and sum("created workflow" in line for line in output) == 3
