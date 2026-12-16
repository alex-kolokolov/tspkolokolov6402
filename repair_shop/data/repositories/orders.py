from sqlalchemy import delete, exists, select
from sqlalchemy.orm import selectinload

from repair_shop.data.models import (
    ACTIVE_STATUSES,
    Device,
    OrderService,
    OrderStatusHistory,
    RepairOrder,
)
from repair_shop.errors import NotFoundError

from .base import Repository


class OrderRepository(Repository):
    async def has_active_order(self, device_id):
        return await self.session.scalar(
            select(
                exists().where(
                    RepairOrder.device_id == device_id,
                    RepairOrder.status.in_(ACTIVE_STATUSES),
                )
            )
        )

    def add_lines(self, order, lines):
        self.session.add_all(
            OrderService(
                order_id=order.id,
                service_id=line.service_id,
                price_kopecks_snapshot=line.price_kopecks,
            )
            for line in lines
        )

    async def replace_lines(self, order, lines):
        await self.session.execute(delete(OrderService).where(OrderService.order_id == order.id))
        self.session.expire(order, ["services"])
        self.add_lines(order, lines)

    def add_history(self, order, actor_id, previous=None, comment=None):
        self.session.add(
            OrderStatusHistory(
                order_id=order.id,
                actor_id=actor_id,
                from_status=previous,
                to_status=order.status,
                comment=comment,
            )
        )

    async def get_order(self, order_id, *, lock=False):
        query = (
            select(RepairOrder)
            .where(RepairOrder.id == order_id)
            .options(
                selectinload(RepairOrder.device),
                selectinload(RepairOrder.services).selectinload(OrderService.service),
                selectinload(RepairOrder.history),
            )
            .execution_options(populate_existing=True)
        )
        if lock:
            query = query.with_for_update()
        order = await self.session.scalar(query)
        if order is None:
            raise NotFoundError(f"Заявка #{order_id} не найдена.")
        return order

    async def list_orders(self, owner_id, status, limit, offset):
        query = (
            select(RepairOrder)
            .join(Device)
            .options(selectinload(RepairOrder.services), selectinload(RepairOrder.device))
            .order_by(RepairOrder.created_at.desc(), RepairOrder.id.desc())
        )
        if owner_id is not None:
            query = query.where(Device.owner_id == owner_id)
        if status is not None:
            query = query.where(RepairOrder.status == status)
        return list(await self.session.scalars(query.limit(limit).offset(offset)))
