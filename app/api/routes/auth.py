from fastapi import APIRouter, Depends

from app.api.deps import current_user, get_app
from app.api.schemas import LoginBody, UserCreate, UserUpdate
from app.services.auth import PERMISSIONS, public_user, require

router = APIRouter(tags=["auth"])


@router.post("/auth/login")
def login(body: LoginBody, app=Depends(get_app)):
    return {
        "access_token": app.auth.login(body.email, body.password),
        "token_type": "bearer",
        "expires_in": app.settings.token_ttl_seconds,
    }


@router.get("/auth/me")
def me(user=Depends(current_user)):
    return {**public_user(user), "permissions": sorted(p for p, r in PERMISSIONS.items() if user["role"] in r)}


@router.get("/users")
def list_users(user=Depends(current_user), app=Depends(get_app)):
    require(user, "user:manage")
    return [public_user(u) for u in app.store.find("users")]


@router.post("/users", status_code=201)
def create_user(body: UserCreate, user=Depends(current_user), app=Depends(get_app)):
    return public_user(app.auth.create_user(body.email, body.password, body.role, actor=user))


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: UserUpdate, user=Depends(current_user), app=Depends(get_app)):
    return public_user(app.auth.set_user(user, user_id, body.role, body.is_active))
