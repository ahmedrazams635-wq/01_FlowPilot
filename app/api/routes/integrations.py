"""Triggers, secrets and read-only operational data."""

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.api.deps import current_user, get_app
from app.api.schemas import EventBody, SecretCreate
from app.core.redaction import redact
from app.errors import PayloadTooLarge
from app.services.auth import require

router = APIRouter()


@router.post("/webhooks/{token}", status_code=202, tags=["triggers"])
async def webhook(
    token: str,
    request: Request,
    response: Response,
    x_flowpilot_timestamp: str | None = Header(None),
    x_flowpilot_signature: str | None = Header(None),
    idempotency_key: str | None = Header(None),
    app=Depends(get_app),
):
    """Signature: sha256=HMAC_SHA256(secret, "<timestamp>.<idempotency key or empty>.<raw body>")."""
    body = bytearray()
    async for chunk in request.stream():  # enforce the limit while reading
        body.extend(chunk)
        if len(body) > app.settings.max_body_bytes:
            raise PayloadTooLarge("Payload is too large")
    result, created = await run_in_threadpool(
        app.triggers.webhook, token, bytes(body), x_flowpilot_timestamp, x_flowpilot_signature, idempotency_key
    )
    if not created:
        response.status_code = 200
    return {**result, "duplicate": not created}


@router.post("/events", status_code=202, tags=["triggers"])
def event(body: EventBody, user=Depends(current_user), app=Depends(get_app)):
    return {"executions": app.triggers.emit_event(user, body.type, body.payload, body.event_id)}


@router.get("/secrets", tags=["secrets"])
def list_secrets(user=Depends(current_user), app=Depends(get_app)):
    return app.secrets.list(user)


@router.post("/secrets", status_code=201, tags=["secrets"])
def create_secret(body: SecretCreate, user=Depends(current_user), app=Depends(get_app)):
    return app.secrets.create(user, body.name, body.value, body.allowed_hosts)


@router.delete("/secrets/{secret_id}", status_code=204, tags=["secrets"])
def delete_secret(secret_id: str, user=Depends(current_user), app=Depends(get_app)):
    app.secrets.delete(user, secret_id)
    return Response(status_code=204)


@router.get("/notifications", tags=["operations"])
def notifications(
    execution_id: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    user=Depends(current_user),
    app=Depends(get_app),
):
    require(user, "execution:read")
    where = {"execution_id": execution_id} if execution_id else {}
    return redact(app.store.find("notifications", where, desc=True, limit=limit))


@router.get("/llm/calls", tags=["operations"])
def llm_calls(
    execution_id: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    user=Depends(current_user),
    app=Depends(get_app),
):
    require(user, "execution:read")
    where = {"execution_id": execution_id} if execution_id else {}
    return app.store.find("llm_calls", where, desc=True, limit=limit)


@router.get("/llm/provider", tags=["operations"])
def llm_provider(user=Depends(current_user), app=Depends(get_app)):
    return {"provider": app.llm.name, "model": app.llm.model, "is_mock": app.llm.is_mock}


@router.get("/audit", tags=["operations"])
def audit(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
    app=Depends(get_app),
):
    require(user, "audit:read")
    return app.store.find("audit_events", desc=True, limit=limit, offset=offset)
