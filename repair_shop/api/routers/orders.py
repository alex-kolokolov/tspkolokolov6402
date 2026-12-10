from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from repair_shop.api.dependencies import (
    get_actor_id,
    get_workshop,
)
from repair_shop.api.notification_publisher import record_event
from repair_shop.api.schemas.orders import (
    HistoryRead,
    OrderCreate,
    OrderPatch,
    OrderPricing,
    OrderRead,
    OrderStatus,
    OrderStatusChange,
)
from repair_shop.service import Workshop

router = APIRouter(
    prefix="/orders",
    tags=["orders"],
)


@router.get("", response_model=list[OrderRead])
async def list_orders(
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
    status: OrderStatus | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    orders = await workshop.list_orders(
        actor_id, status=status, limit=limit, offset=offset
    )
    return [OrderRead.model_validate(order) for order in orders]


@router.post("", response_model=OrderRead, status_code=201)
async def create_order(
    data: OrderCreate,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    order = await workshop.create_order(
        actor_id,
        data.device_id,
        data.problem_description,
        data.service_ids,
        expected_total_kopecks=data.expected_total_kopecks,
        promo_code=data.promo_code,
    )
    record_event(workshop.session, order, "order.created")
    return OrderRead.model_validate(order)


@router.get("/{order_id}", response_model=OrderRead)
async def get_order(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    return OrderRead.model_validate(await workshop.get_order(actor_id, order_id))


@router.patch("/{order_id}", response_model=OrderRead)
async def update_order(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: OrderPatch,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    order = await workshop.update_order(actor_id, order_id, data.problem_description)
    return OrderRead.model_validate(order)


@router.put("/{order_id}/services", response_model=OrderRead)
async def replace_order_services(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: OrderPricing,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    order = await workshop.replace_order_services(
        actor_id,
        order_id,
        data.service_ids,
        expected_total_kopecks=data.expected_total_kopecks,
        promo_code=data.promo_code,
    )
    return OrderRead.model_validate(order)


@router.patch("/{order_id}/status", response_model=OrderRead)
async def change_status(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: OrderStatusChange,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    order = await workshop.change_status(
        actor_id, order_id, data.to_status, data.comment
    )
    record_event(
        workshop.session, order, "order.status_changed", user_id=order.device.owner_id
    )
    return OrderRead.model_validate(order)


@router.get("/{order_id}/history", response_model=list[HistoryRead])
async def get_history(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    history = await workshop.get_history(actor_id, order_id)
    return [HistoryRead.model_validate(item) for item in history]


@router.delete("/{order_id}", status_code=204, response_class=Response)
async def cancel_order(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    order = await workshop.delete_order(actor_id, order_id)
    record_event(
        workshop.session, order, "order.status_changed", user_id=order.device.owner_id
    )
    return Response(status_code=204)
