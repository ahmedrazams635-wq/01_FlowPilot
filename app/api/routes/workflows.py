from fastapi import APIRouter, Depends, Header, Query, Response

from app.api.deps import current_user, get_app
from app.api.schemas import DuplicateBody, ExecuteBody, ValidateBody, WorkflowCreate, WorkflowUpdate
from app.domain.workflow import NODE_CONFIGS, parse_definition, topological_order
from app.services.auth import require

router = APIRouter(tags=["workflows"])


@router.get("/node-types")
def node_types(user=Depends(current_user)):
    """JSON Schemas for every node configuration, for building editor forms."""
    return {name: model.model_json_schema() for name, model in NODE_CONFIGS.items()}


@router.post("/workflows/validate")
def validate(body: ValidateBody, user=Depends(current_user)):
    require(user, "workflow:read")
    return {"valid": True, "execution_order": topological_order(parse_definition(body.definition))}


@router.get("/workflows")
def list_workflows(
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user=Depends(current_user), app=Depends(get_app)
):
    return app.workflows.list(user, limit, offset)


@router.post("/workflows", status_code=201)
def create(body: WorkflowCreate, user=Depends(current_user), app=Depends(get_app)):
    workflow, secret = app.workflows.create(user, body.name, body.definition, body.description)
    return {**workflow, "webhook_secret": secret}


@router.get("/workflows/{workflow_id}")
def get(workflow_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.workflows.get(user, workflow_id)


@router.patch("/workflows/{workflow_id}")
def update(workflow_id: str, body: WorkflowUpdate, user=Depends(current_user), app=Depends(get_app)):
    return app.workflows.update(user, workflow_id, body.name, body.description, body.definition)


@router.delete("/workflows/{workflow_id}", status_code=204)
def delete(workflow_id: str, user=Depends(current_user), app=Depends(get_app)):
    app.workflows.delete(user, workflow_id)
    return Response(status_code=204)


@router.get("/workflows/{workflow_id}/versions")
def versions(workflow_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.workflows.versions(user, workflow_id)


@router.post("/workflows/{workflow_id}/duplicate", status_code=201)
def duplicate(workflow_id: str, body: DuplicateBody, user=Depends(current_user), app=Depends(get_app)):
    workflow, secret = app.workflows.duplicate(user, workflow_id, body.name)
    return {**workflow, "webhook_secret": secret}


@router.post("/workflows/{workflow_id}/activate")
def activate(workflow_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.workflows.set_active(user, workflow_id, True)


@router.post("/workflows/{workflow_id}/deactivate")
def deactivate(workflow_id: str, user=Depends(current_user), app=Depends(get_app)):
    return app.workflows.set_active(user, workflow_id, False)


@router.post("/workflows/{workflow_id}/webhook-secret")
def rotate_secret(workflow_id: str, user=Depends(current_user), app=Depends(get_app)):
    return {"webhook_secret": app.workflows.rotate_webhook_secret(user, workflow_id)}


@router.post("/workflows/{workflow_id}/execute", status_code=202)
def execute(
    workflow_id: str,
    body: ExecuteBody,
    response: Response,
    idempotency_key: str | None = Header(None),
    user=Depends(current_user),
    app=Depends(get_app),
):
    execution, created = app.executions.run_manual(user, workflow_id, body.payload, idempotency_key)
    if not created:
        response.status_code = 200
    return execution
