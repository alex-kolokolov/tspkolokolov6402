from typing import Annotated

from fastapi import APIRouter, Path, Query, Request, Response

from repair_shop.api.clients.publisher import build_event, publish_event
from repair_shop.api.dependencies import (
    ActorId,
    DbSession,
    OrderServiceDep,
)
from repair_shop.api.schemas.orders import (
    HistoryRead,
    OrderCreate,
    OrderPatch,
    OrderPricing,
    OrderRead,
    OrderStatus,
    OrderStatusChange,
)

router = APIRouter(
    prefix="/orders",
    tags=["orders"],
)


@router.get("", response_model=list[OrderRead])
async def list_orders(
    actor_id: ActorId,
    order_service: OrderServiceDep,
    status: OrderStatus | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    orders = await order_service.list_orders(actor_id, status=status, limit=limit, offset=offset)
    return [OrderRead.model_validate(order) for order in orders]


@router.post("", response_model=OrderRead, status_code=201)
async def create_order(
    data: OrderCreate,
    request: Request,
    session: DbSession,
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    order = await order_service.create_order(
        actor_id,
        data.device_id,
        data.problem_description,
        data.service_ids,
        expected_total_kopecks=data.expected_total_kopecks,
        promo_code=data.promo_code,
    )
    result = OrderRead.model_validate(order)
    event = build_event(order, "order.created")
    await session.commit()
    await publish_event(request.app.state.rabbitmq_channel, event)
    return result


@router.get("/{order_id}", response_model=OrderRead)
async def get_order(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    return OrderRead.model_validate(await order_service.get_order(actor_id, order_id))


@router.patch("/{order_id}", response_model=OrderRead)
async def update_order(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: OrderPatch,
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    order = await order_service.update_order(actor_id, order_id, data.problem_description)
    return OrderRead.model_validate(order)


@router.put("/{order_id}/services", response_model=OrderRead)
async def replace_order_services(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    data: OrderPricing,
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    order = await order_service.replace_order_services(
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
    request: Request,
    session: DbSession,
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    order = await order_service.change_status(actor_id, order_id, data.to_status, data.comment)
    result = OrderRead.model_validate(order)
    event = build_event(order, "order.status_changed")
    await session.commit()
    await publish_event(request.app.state.rabbitmq_channel, event)
    return result


@router.get("/{order_id}/history", response_model=list[HistoryRead])
async def get_history(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    history = await order_service.get_history(actor_id, order_id)
    return [HistoryRead.model_validate(item) for item in history]


@router.delete("/{order_id}", status_code=204, response_class=Response)
async def cancel_order(
    order_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    request: Request,
    session: DbSession,
    actor_id: ActorId,
    order_service: OrderServiceDep,
):
    order = await order_service.delete_order(actor_id, order_id)
    event = build_event(order, "order.status_changed")
    await session.commit()
    await publish_event(request.app.state.rabbitmq_channel, event)
    return Response(status_code=204)
