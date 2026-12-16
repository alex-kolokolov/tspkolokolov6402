from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from repair_shop.api.auth import create_access_token
from repair_shop.api.dependencies import (
    UserServiceDep,
    get_auth_settings,
)
from repair_shop.api.schemas.auth import LoginRequest, TokenResponse
from repair_shop.api.schemas.users import RegisterRequest, UserRead
from repair_shop.errors import PermissionDenied
from repair_shop.shared.settings import AuthSettings

router = APIRouter(tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=201)
async def register(
    data: RegisterRequest,
    user_service: UserServiceDep,
):
    user = await user_service.register_client(**data.model_dump())
    return UserRead.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    response: Response,
    user_service: UserServiceDep,
    settings: Annotated[AuthSettings, Depends(get_auth_settings)],
):
    try:
        user = await user_service.authenticate(data.email, data.password)
    except PermissionDenied as exc:
        raise HTTPException(
            status_code=401,
            detail="Неверный email или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    response.headers["Cache-Control"] = "no-store"
    return create_access_token(user.id, settings)
