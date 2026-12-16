from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from repair_shop.api.dependencies import ActorId, CurrentUser, UserServiceDep
from repair_shop.api.schemas.users import UserPatch, UserRead

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", response_model=UserRead)
async def update_me(
    data: UserPatch,
    actor_id: ActorId,
    user_service: UserServiceDep,
):
    user = await user_service.update_user(actor_id, actor_id, **data.model_dump(exclude_unset=True))
    return UserRead.model_validate(user)


@router.delete("/me", status_code=204, response_class=Response)
async def delete_me(
    actor_id: ActorId,
    user_service: UserServiceDep,
):
    await user_service.delete_user(actor_id, actor_id)
    return Response(status_code=204)


@router.get("", response_model=list[UserRead])
async def list_users(
    actor_id: ActorId,
    user_service: UserServiceDep,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    users = await user_service.list_users(actor_id, limit=limit, offset=offset)
    return [UserRead.model_validate(user) for user in users]


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser):
    return user


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    user_service: UserServiceDep,
):
    return UserRead.model_validate(await user_service.get_user(actor_id, user_id))


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: UserPatch,
    actor_id: ActorId,
    user_service: UserServiceDep,
):
    user = await user_service.update_user(actor_id, user_id, **data.model_dump(exclude_unset=True))
    return UserRead.model_validate(user)


@router.delete("/{user_id}", status_code=204, response_class=Response)
async def delete_user(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    user_service: UserServiceDep,
):
    await user_service.delete_user(actor_id, user_id)
    return Response(status_code=204)


@router.post("/{user_id}/appoint-technician", response_model=UserRead)
async def appoint_technician(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    user_service: UserServiceDep,
):
    return UserRead.model_validate(await user_service.appoint_technician(actor_id, user_id))
