from fastapi import APIRouter, Depends, HTTPException, Response

from repair_shop.api.dependencies import (
    get_auth_settings,
    get_workshop,
)
from repair_shop.api.schemas.auth import LoginRequest, TokenResponse
from repair_shop.api.schemas.users import RegisterRequest, UserRead
from repair_shop.api.security import create_access_token
from repair_shop.api.settings import AuthSettings
from repair_shop.errors import PermissionDenied
from repair_shop.service import Workshop

router = APIRouter(tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=201)
async def register(
    data: RegisterRequest,
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    user = await workshop.register_client(**data.model_dump())
    return UserRead.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    response: Response,
    workshop: Workshop = Depends(get_workshop, scope="function"),
    settings: AuthSettings = Depends(get_auth_settings),
):
    try:
        user = await workshop.authenticate(data.email, data.password)
    except PermissionDenied as exc:
        raise HTTPException(
            status_code=401,
            detail="Неверный email или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    response.headers["Cache-Control"] = "no-store"
    return create_access_token(user.id, settings)
