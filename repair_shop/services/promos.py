from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.contracts.pricing import PromoRule, normalize_promo_code
from repair_shop.data.models import PromoCode
from repair_shop.data.repositories.catalog import CatalogRepository
from repair_shop.errors import NotFoundError

from .permissions import require_actor
from .validation import check_page


class PromoService:
    def __init__(self, session: AsyncSession):
        self.repo = CatalogRepository(session)

    async def list_promo_codes(self, actor_id, *, limit=50, offset=0):
        await require_actor(self.repo, actor_id, {"admin"})
        check_page(limit, offset)
        return await self.repo.list_promos(limit, offset)

    async def add_promo_code(self, actor_id, code, discount_percent):
        await require_actor(self.repo, actor_id, {"admin"})
        promo = PromoRule(normalize_promo_code(code), discount_percent)
        return await self.repo.add(
            PromoCode(code=promo.code, discount_percent=promo.discount_percent)
        )

    async def deactivate_promo_code(self, actor_id, code):
        await require_actor(self.repo, actor_id, {"admin"})
        code = normalize_promo_code(code)
        promo = await self.repo.promo(code, lock=True)
        if promo is None:
            raise NotFoundError(f"Промокод {code} не найден.")
        await self.repo.update(promo, is_active=False)
