"""HTTP-level tests. Require fastapi and httpx (requirements-dev.txt)."""

import json
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import samples  # noqa: E402
from app.api.main import create_app  # noqa: E402
from app.core.clock import Clock  # noqa: E402
from app.core.security import sign_webhook  # noqa: E402
from tests.conftest import PASSWORD, make_app  # noqa: E402


@pytest.fixture
def api():
    app, users, _ = make_app()
    for part in (app.auth, app.triggers):  # tokens and signatures need real time
        part.clock = Clock()
    client = TestClient(create_app(app))

    def auth(role):
        response = client.post("/api/v1/auth/login", json={"email": f"{role}@example.com", "password": PASSWORD})
        assert response.status_code == 200
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return client, auth


def create(client, headers, name="customer_email"):
    sample = samples.load(name)
    response = client.post(
        "/api/v1/workflows", headers=headers, json={"name": sample["name"], "definition": sample["definition"]}
    )
    assert response.status_code == 201, response.text
    return sample, response.json()


def test_health_and_openapi(api):
    client, _ = api
    assert client.get("/health").json()["llm_is_mock"] is True
    assert "/api/v1/workflows/{workflow_id}/execute" in client.get("/openapi.json").json()["paths"]


def test_authentication_and_authorization(api):
    client, auth = api
    assert client.get("/api/v1/workflows").status_code == 401
    assert client.get("/api/v1/workflows", headers=auth("viewer")).status_code == 200
    response = client.post("/api/v1/workflows", headers=auth("viewer"), json={"name": "x", "definition": {}})
    assert response.status_code == 403


def test_validation_errors_do_not_echo_input(api):
    client, _ = api
    response = client.post("/api/v1/auth/login", json={"email": "a", "password": "leak-me", "extra": 1})
    assert response.status_code == 422 and "leak-me" not in response.text


def test_email_workflow_end_to_end(api):
    client, auth = api
    editor = auth("editor")
    sample, workflow = create(client, editor)
    started = client.post(
        f"/api/v1/workflows/{workflow['id']}/execute", headers=editor, json={"payload": sample["example_payload"]}
    )
    assert started.status_code == 202 and started.json()["status"] == "awaiting_approval"
    approver = auth("approver")
    approval = client.get("/api/v1/approvals", headers=approver).json()[0]
    decided = client.post(
        f"/api/v1/approvals/{approval['id']}/decision", headers=approver, json={"decision": "approved"}
    )
    assert decided.status_code == 200
    detail = client.get(f"/api/v1/executions/{started.json()['id']}", headers=editor).json()
    assert detail["status"] == "succeeded"
    assert client.delete(f"/api/v1/workflows/{workflow['id']}", headers=editor).status_code == 204


def test_webhook_endpoint_is_idempotent(api):
    client, auth = api
    editor = auth("editor")
    _, workflow = create(client, editor, "lead_processing")
    client.post(f"/api/v1/workflows/{workflow['id']}/activate", headers=editor)
    body = json.dumps({"email": "a@b.co", "message": "pricing"}).encode()
    stamp = str(int(time.time()))
    headers = {
        "X-FlowPilot-Timestamp": stamp,
        "Idempotency-Key": "k1",
        "X-FlowPilot-Signature": sign_webhook(workflow["webhook_secret"], stamp, "k1", body),
    }
    first = client.post(workflow["webhook_path"], content=body, headers=headers)
    second = client.post(workflow["webhook_path"], content=body, headers=headers)
    assert (first.status_code, second.status_code) == (202, 200)
    assert first.json()["execution_id"] == second.json()["execution_id"]
