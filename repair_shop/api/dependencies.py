from collections.abc import AsyncIterator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.api.schemas.users import UserRead
from repair_shop.errors import NotFoundError
from repair_shop.services.catalog import CatalogService
from repair_shop.services.devices import DeviceService
from repair_shop.services.estimates import EstimateService
from repair_shop.services.orders import OrderService
from repair_shop.services.promos import PromoService
from repair_shop.services.users import UserService
from repair_shop.shared.jwt import decode_access_token
from repair_shop.shared.settings import AuthSettings

bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.database.transaction() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_session, scope="function")]


async def get_user_service(session: DbSession) -> UserService:
    return UserService(session)


async def get_device_service(session: DbSession) -> DeviceService:
    return DeviceService(session)


async def get_catalog_service(session: DbSession) -> CatalogService:
    return CatalogService(session)


async def get_promo_service(session: DbSession) -> PromoService:
    return PromoService(session)


async def get_estimate_service(request: Request, session: DbSession) -> EstimateService:
    return EstimateService(session, request.app.state.pricing.calculate)


async def get_order_service(
    session: DbSession, estimates: Annotated[EstimateService, Depends(get_estimate_service)]
) -> OrderService:
    return OrderService(session, estimates)


async def get_auth_settings(request: Request) -> AuthSettings:
    return request.app.state.auth_settings


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[AuthSettings, Depends(get_auth_settings)],
    users: Annotated[UserService, Depends(get_user_service)],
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
        user = await users.get_user(user_id, user_id)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=401,
            detail="Пользователь больше не существует",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return UserRead.model_validate(user)


async def get_actor_id(user: Annotated[UserRead, Depends(get_current_user)]) -> int:
    return user.id


ActorId = Annotated[int, Depends(get_actor_id)]
CurrentUser = Annotated[UserRead, Depends(get_current_user)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
DeviceServiceDep = Annotated[DeviceService, Depends(get_device_service)]
CatalogServiceDep = Annotated[CatalogService, Depends(get_catalog_service)]
PromoServiceDep = Annotated[PromoService, Depends(get_promo_service)]
EstimateServiceDep = Annotated[EstimateService, Depends(get_estimate_service)]
OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]
