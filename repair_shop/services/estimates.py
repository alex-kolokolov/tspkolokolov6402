from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.contracts.pricing import Estimate, normalize_promo_code
from repair_shop.data.repositories.catalog import CatalogRepository
from repair_shop.errors import ConflictError, ValidationError

from .catalog import selected_lines
from .permissions import require_actor

Calculate = Callable[[list[int], str | None], Awaitable[Estimate]]


class EstimateService:
    def __init__(self, session: AsyncSession, calculate: Calculate):
        self.repo = CatalogRepository(session)
        self.calculate = calculate

    async def calculate_estimate(self, actor_id, service_ids, promo_code=None):
        await require_actor(self.repo, actor_id)
        code = normalize_promo_code(promo_code) if promo_code is not None else None
        return await self.calculate(service_ids, code)

    async def active_promo(self, code):
        promo = await self.repo.promo(normalize_promo_code(code), lock=True)
        return promo if promo is not None and promo.is_active else None

    async def confirm_price(self, service_ids, promo_code, expected_total_kopecks):
        if type(expected_total_kopecks) is not int or expected_total_kopecks < 0:
            raise ValidationError("Ожидаемый итог должен быть целым неотрицательным числом копеек.")
        if promo_code is not None:
            promo = await self.active_promo(promo_code)
            if promo is None:
                raise ConflictError("Промокод недействителен. Повторите расчёт стоимости.")
            promo_code = promo.code

        estimate = await self.calculate(service_ids, promo_code)
        # Между расчётом в gRPC и сохранением заявки каталог мог измениться.
        current = await selected_lines(self.repo, service_ids, lock=True)
        if estimate.lines != current or estimate.total_kopecks != expected_total_kopecks:
            raise ConflictError("Стоимость изменилась. Повторите расчёт.")
        return estimate
