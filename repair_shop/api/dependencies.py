from collections.abc import AsyncIterator

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from repair_shop.api.pricing import PricingClient
from repair_shop.api.schemas.users import UserRead
from repair_shop.api.security import decode_access_token
from repair_shop.api.settings import AuthSettings
from repair_shop.data.db import Database
from repair_shop.errors import NotFoundError
from repair_shop.service import Workshop

bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")


async def get_workshop(request: Request) -> AsyncIterator[Workshop]:
    database: Database = request.app.state.database
    pricing: PricingClient = request.app.state.pricing
    async with database.transaction() as session:
        yield Workshop(session, price_estimate=pricing.calculate)


async def get_auth_settings(request: Request) -> AuthSettings:
    return request.app.state.auth_settings


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    settings: AuthSettings = Depends(get_auth_settings),
    workshop: Workshop = Depends(get_workshop, scope="function"),
) -> UserRead:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Требуется Bearer-токен",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = decode_access_token(credentials.credentials, settings)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=401,
            detail="Токен недействителен или истёк",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    try:
        user = await workshop.get_user(user_id, user_id)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=401,
            detail="Пользователь больше не существует",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return UserRead.model_validate(user)


async def get_actor_id(user: UserRead = Depends(get_current_user)) -> int:
    return user.id
