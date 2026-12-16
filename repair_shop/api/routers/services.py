from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from repair_shop.api.dependencies import (
    ActorId,
    CatalogServiceDep,
)
from repair_shop.api.schemas.services import ServiceCreate, ServicePatch, ServiceRead

router = APIRouter(
    prefix="/services",
    tags=["services"],
)


@router.get("", response_model=list[ServiceRead])
async def list_services(
    actor_id: ActorId,
    catalog_service: CatalogServiceDep,
    include_inactive: bool = False,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    services = await catalog_service.list_services(
        actor_id, include_inactive=include_inactive, limit=limit, offset=offset
    )
    return [ServiceRead.model_validate(service) for service in services]


@router.post("", response_model=ServiceRead, status_code=201)
async def create_service(
    data: ServiceCreate,
    actor_id: ActorId,
    catalog_service: CatalogServiceDep,
):
    service = await catalog_service.add_service(actor_id, **data.model_dump())
    return ServiceRead.model_validate(service)


@router.get("/{service_id}", response_model=ServiceRead)
async def get_service(
    service_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    catalog_service: CatalogServiceDep,
):
    return ServiceRead.model_validate(await catalog_service.get_service(actor_id, service_id))


@router.patch("/{service_id}", response_model=ServiceRead)
async def update_service(
    service_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: ServicePatch,
    actor_id: ActorId,
    catalog_service: CatalogServiceDep,
):
    service = await catalog_service.update_service(
        actor_id, service_id, **data.model_dump(exclude_unset=True)
    )
    return ServiceRead.model_validate(service)


@router.delete("/{service_id}", status_code=204, response_class=Response)
async def delete_service(
    service_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    catalog_service: CatalogServiceDep,
):
    await catalog_service.delete_service(actor_id, service_id)
    return Response(status_code=204)
