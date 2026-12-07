from fastapi import APIRouter, Depends, Query

from app.api.deps import current_user, get_app
from app.api.schemas import DecisionBody

router = APIRouter(tags=["executions"])


@router.get("/executions")
def list_executions(
    workflow_id: str | None = None,
    status: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
    app=Depends(get_app),
):
    return app.executions.list(user, workflow_id, status, limit, offset)


@router.get("/executions/{execution_id}")
def get_execution(execution_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.executions.get(user, execution_id)


@router.get("/executions/{execution_id}/logs")
def logs(execution_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.executions.logs(user, execution_id)


@router.post("/executions/{execution_id}/cancel")
def cancel(execution_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.executions.cancel(user, execution_id)


@router.get("/approvals")
def approvals(
    status: str | None = "pending",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user=Depends(current_user),
    app=Depends(get_app),
):
    return app.approvals.list(user, None if status == "all" else status, limit, offset)


@router.get("/approvals/{approval_id}")
def approval(approval_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.approvals.get(user, approval_id)


@router.post("/approvals/{approval_id}/decision")
def decide(approval_id: str, body: DecisionBody, user=Depends(current_user), app=Depends(get_app)):
    return app.approvals.decide(user, approval_id, body.decision, body.comment)
