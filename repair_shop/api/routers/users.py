from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from repair_shop.api.dependencies import get_actor_id, get_workshop, get_current_user
from repair_shop.api.schemas.users import UserPatch, UserRead
from repair_shop.service import Workshop

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", response_model=UserRead)
async def update_me(
    data: UserPatch,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    user = await workshop.update_user(
        actor_id, actor_id, **data.model_dump(exclude_unset=True)
    )
    return UserRead.model_validate(user)


@router.delete("/me", status_code=204, response_class=Response)
async def delete_me(
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    await workshop.delete_user(actor_id, actor_id)
    return Response(status_code=204)


@router.get("", response_model=list[UserRead])
async def list_users(
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    users = await workshop.list_users(actor_id, limit=limit, offset=offset)
    return [UserRead.model_validate(user) for user in users]


@router.get("/me", response_model=UserRead)
async def me(user: UserRead = Depends(get_current_user)):
    return user


@router.get("/{user_id}", response_model=UserRead)
async def get_user(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    return UserRead.model_validate(await workshop.get_user(actor_id, user_id))


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: UserPatch,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    user = await workshop.update_user(
        actor_id, user_id, **data.model_dump(exclude_unset=True)
    )
    return UserRead.model_validate(user)


@router.delete("/{user_id}", status_code=204, response_class=Response)
async def delete_user(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    await workshop.delete_user(actor_id, user_id)
    return Response(status_code=204)


@router.post("/{user_id}/appoint-technician", response_model=UserRead)
async def appoint_technician(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    return UserRead.model_validate(await workshop.appoint_technician(actor_id, user_id))
