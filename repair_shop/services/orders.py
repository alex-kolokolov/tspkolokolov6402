from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.data.models import Device, RepairOrder
from repair_shop.data.repositories.orders import OrderRepository
from repair_shop.errors import ConflictError, PermissionDenied, ValidationError

from .estimates import EstimateService
from .permissions import require_actor, require_owner
from .validation import check_page, clean_text

TRANSITIONS = {
    "new": {"diagnostics", "cancelled"},
    "diagnostics": {"in_progress", "cancelled"},
    "in_progress": {"ready"},
    "ready": {"completed"},
    "completed": set(),
    "cancelled": set(),
}


class OrderService:
    def __init__(self, session: AsyncSession, estimates: EstimateService):
        self.session = session
        self.repo = OrderRepository(session)
        self.estimates = estimates

    def _touch(self, order):
        order.updated_at = max(datetime.now(UTC), order.created_at)

    async def create_order(
        self,
        actor_id,
        device_id,
        problem_description,
        service_ids,
        *,
        expected_total_kopecks,
        promo_code=None,
    ):
        device = await self.repo.get(Device, device_id, lock=True)
        await require_owner(self.repo, actor_id, device)
        description = clean_text(problem_description, "Неисправность", 10, 3000)
        if await self.repo.has_active_order(device_id):
            raise ConflictError("Для устройства уже существует активная заявка.")
        confirmed = await self.estimates.confirm_price(
            service_ids, promo_code, expected_total_kopecks
        )
        order = await self.repo.add(
            RepairOrder(
                device_id=device_id,
                problem_description=description,
                promo_code=confirmed.promo_code,
                discount_kopecks=Decimal(confirmed.discount_kopecks),
            )
        )
        self.repo.add_lines(order, confirmed.lines)
        self.repo.add_history(order, actor_id)
        await self.session.flush()
        return await self.get_order(actor_id, order.id)

    async def get_order(self, actor_id, order_id, *, lock=False):
        actor = await require_actor(self.repo, actor_id)
        order = await self.repo.get_order(order_id, lock=lock)
        if actor.role == "client" and order.device.owner_id != actor_id:
            raise PermissionDenied("Заявка принадлежит другому клиенту.")
        return order

    async def list_orders(self, actor_id, *, status=None, limit=50, offset=0):
        actor = await require_actor(self.repo, actor_id)
        check_page(limit, offset)
        if status is not None and status not in TRANSITIONS:
            raise ValidationError("Неизвестный статус.")
        owner_id = actor.id if actor.role == "client" else None
        return await self.repo.list_orders(owner_id, status, limit, offset)

    async def update_order(self, actor_id, order_id, problem_description):
        order = await self.get_order(actor_id, order_id, lock=True)
        await require_owner(self.repo, actor_id, order.device)
        if order.status != "new":
            raise ConflictError("Редактировать описание можно только у новой заявки.")
        order.problem_description = clean_text(problem_description, "Неисправность", 10, 3000)
        self._touch(order)
        await self.session.flush()
        return order

    async def replace_order_services(
        self, actor_id, order_id, service_ids, *, expected_total_kopecks, promo_code=None
    ):
        await require_actor(self.repo, actor_id, {"technician"})
        order = await self.get_order(actor_id, order_id, lock=True)
        if order.status != "diagnostics":
            raise ConflictError("Уточнять услуги можно только во время диагностики.")
        if order.promo_code is not None and promo_code != order.promo_code:
            old_rule = await self.estimates.active_promo(order.promo_code)
            if old_rule is not None:
                raise ConflictError("Повторите расчёт с промокодом заявки.")
        confirmed = await self.estimates.confirm_price(
            service_ids, promo_code, expected_total_kopecks
        )
        await self.repo.replace_lines(order, confirmed.lines)
        order.promo_code = confirmed.promo_code
        order.discount_kopecks = Decimal(confirmed.discount_kopecks)
        self._touch(order)
        await self.session.flush()
        return await self.get_order(actor_id, order_id)

    async def change_status(self, actor_id, order_id, to_status, comment=None):
        actor = await require_actor(self.repo, actor_id)
        order = await self.get_order(actor_id, order_id, lock=True)
        if actor.role == "client":
            if order.status != "new" or to_status != "cancelled":
                raise PermissionDenied("Клиент может только отменить свою новую заявку.")
        elif actor.role != "technician":
            raise PermissionDenied("Статусы ремонта меняет мастер.")
        if to_status not in TRANSITIONS[order.status]:
            raise ConflictError(f"Переход {order.status} → {to_status} запрещён.")
        if comment is not None:
            comment = clean_text(comment, "Комментарий", 0, 1000)
        previous = order.status
        order.status = to_status
        self._touch(order)
        self.repo.add_history(order, actor_id, previous, comment)
        await self.session.flush()
        return await self.get_order(actor_id, order_id)

    async def delete_order(self, actor_id, order_id, comment=None):
        """Логическое удаление заявки посредством разрешённой отмены."""
        return await self.change_status(actor_id, order_id, "cancelled", comment)

    async def get_history(self, actor_id, order_id):
        return (await self.get_order(actor_id, order_id)).history
