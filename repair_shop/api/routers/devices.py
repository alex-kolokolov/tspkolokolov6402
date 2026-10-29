from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from repair_shop.api.dependencies import (
    get_actor_id,
    get_workshop,
)
from repair_shop.api.schemas.devices import DeviceCreate, DevicePatch, DeviceRead
from repair_shop.service import Workshop

router = APIRouter(
    prefix="/devices",
    tags=["devices"],
)


@router.get("", response_model=list[DeviceRead])
async def list_devices(
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    devices = await workshop.list_devices(actor_id, limit=limit, offset=offset)
    return [DeviceRead.model_validate(device) for device in devices]


@router.post("", response_model=DeviceRead, status_code=201)
async def create_device(
    data: DeviceCreate,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    device = await workshop.add_device(actor_id, **data.model_dump())
    return DeviceRead.model_validate(device)


@router.get("/{device_id}", response_model=DeviceRead)
async def get_device(
    device_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    return DeviceRead.model_validate(await workshop.get_device(actor_id, device_id))


@router.patch("/{device_id}", response_model=DeviceRead)
async def update_device(
    device_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: DevicePatch,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    changes = data.model_dump(exclude_unset=True)
    device = await workshop.update_device(actor_id, device_id, **changes)
    return DeviceRead.model_validate(device)


@router.delete("/{device_id}", status_code=204, response_class=Response)
async def delete_device(
    device_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    await workshop.delete_device(actor_id, device_id)
    return Response(status_code=204)
