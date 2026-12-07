"""FastAPI application factory. Run: `uvicorn app.api.main:create_app --factory`."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, executions, integrations, workflows
from app.config import Settings
from app.container import Container, build_container
from app.errors import AppError

PREFIX = "/api/v1"


def _error(status: int, code: str, message: str, details: list | None = None) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": details or []}}, status, headers=headers
    )


def create_app(container: Container | None = None) -> FastAPI:
    container = container or build_container(Settings.from_env())
    production = container.settings.environment == "production"
    app = FastAPI(
        title="FlowPilot API",
        version="0.1.0",
        description="AI business workflow automation platform",
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
    )
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=container.settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    @app.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError):
        return _error(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    def handle_request_validation(request: Request, exc: RequestValidationError):
        # Never echo submitted values (they may contain passwords or secrets).
        details = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        return _error(422, "validation_failed", "Invalid request", details)

    @app.get("/health", tags=["operations"])
    def health():
        return {"status": "ok", "llm_provider": container.llm.name, "llm_is_mock": container.llm.is_mock}

    for module in (auth, workflows, executions, integrations):
        app.include_router(module.router, prefix=PREFIX)
    return app
