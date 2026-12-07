from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.container import Container
from app.errors import AuthError

bearer = HTTPBearer(auto_error=False)


def get_app(request: Request) -> Container:
    return request.app.state.container


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer), app: Container = Depends(get_app)
) -> dict:
    if credentials is None:
        raise AuthError("Authentication required")
    return app.auth.authenticate(credentials.credentials)
