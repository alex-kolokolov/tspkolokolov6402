from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.contracts.pricing import EstimateLine
from repair_shop.data.models import ServiceType
from repair_shop.data.repositories.catalog import CatalogRepository
from repair_shop.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)

from .permissions import require_actor
from .validation import check_page, clean_text, money


class CatalogService:
    def __init__(self, session: AsyncSession):
        self.repo = CatalogRepository(session)

    async def add_service(self, actor_id, name, description, price_kopecks):
        await require_actor(self.repo, actor_id, {"technician"})
        return await self.repo.add(
            ServiceType(
                name=clean_text(name, "Название услуги", 3, 120),
                description=clean_text(description, "Описание услуги", 5, 2000),
                price_kopecks=money(price_kopecks),
            )
        )

    async def get_service(self, actor_id, service_id):
        actor = await require_actor(self.repo, actor_id)
        service = await self.repo.get(ServiceType, service_id)
        if actor.role == "client" and not service.is_active:
            raise NotFoundError("Услуга не найдена.")
        return service

    async def list_services(self, actor_id, *, include_inactive=False, limit=50, offset=0):
        actor = await require_actor(self.repo, actor_id)
        check_page(limit, offset)
        if include_inactive and actor.role == "client":
            raise PermissionDenied("Неактивные услуги доступны персоналу.")
        return await self.repo.list_services(include_inactive, limit, offset)

    async def update_service(
        self,
        actor_id,
        service_id,
        *,
        name=None,
        description=None,
        price_kopecks=None,
        is_active=None,
    ):
        await require_actor(self.repo, actor_id, {"technician"})
        service = await self.repo.get(ServiceType, service_id, lock=True)
        changes = {}
        if name is not None:
            changes["name"] = clean_text(name, "Название услуги", 3, 120)
        if description is not None:
            changes["description"] = clean_text(description, "Описание услуги", 5, 2000)
        if price_kopecks is not None:
            changes["price_kopecks"] = money(price_kopecks)
        if is_active is not None:
            if type(is_active) is not bool:
                raise ValidationError("is_active должен быть булевым значением.")
            changes["is_active"] = is_active
        if any((getattr(service, field) != value for field, value in changes.items())):
            changes["version"] = service.version + 1
        return await self.repo.update(service, **changes)

    async def delete_service(self, actor_id, service_id):
        """Логическое удаление: старые заявки сохраняют услугу и снимок цены."""
        return await self.update_service(actor_id, service_id, is_active=False)


async def selected_lines(repo: CatalogRepository, service_ids, *, lock=False):
    ids = tuple(service_ids)
    if not ids or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValidationError("Нужен непустой список уникальных положительных ID услуг.")
    services = await repo.selected(ids, lock=lock)
    if len(services) != len(ids):
        raise NotFoundError("Некоторые услуги не найдены.")
    if any(not item.is_active for item in services):
        raise ConflictError("Неактивные услуги нельзя добавлять в заявку.")
    return tuple(EstimateLine(item.id, item.price_kopecks, item.version) for item in services)
