from sqlalchemy import select

from repair_shop.data.models import PromoCode, ServiceType

from .base import Repository


class CatalogRepository(Repository):
    async def list_services(self, include_inactive, limit, offset):
        query = select(ServiceType).order_by(ServiceType.id)
        if not include_inactive:
            query = query.where(ServiceType.is_active.is_(True))
        return list(await self.session.scalars(query.limit(limit).offset(offset)))

    async def selected(self, ids, *, lock=False):
        query = select(ServiceType).where(ServiceType.id.in_(ids)).order_by(ServiceType.id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return list(await self.session.scalars(query))

    async def list_promos(self, limit, offset):
        query = select(PromoCode).order_by(PromoCode.code).limit(limit).offset(offset)
        return list(await self.session.scalars(query))

    async def promo(self, code, *, lock=False):
        query = select(PromoCode).where(PromoCode.code == code)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(query)
