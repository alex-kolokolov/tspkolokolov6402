from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.data.models import ServiceType
from repair_shop.errors import ConflictError, NotFoundError, ValidationError

from repair_shop.contracts.pricing import EstimateLine


async def get_selected_services(
    session: AsyncSession, service_ids: Iterable[int], *, lock: bool = False
) -> list[ServiceType]:
    ids = tuple(service_ids)
    if (
        not ids
        or any(type(service_id) is not int or service_id <= 0 for service_id in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValidationError("Нужен непустой список уникальных положительных ID услуг.")

    query = select(ServiceType).where(ServiceType.id.in_(ids)).order_by(ServiceType.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    services = list(await session.scalars(query))
    if len(services) != len(ids):
        raise NotFoundError("Некоторые услуги не найдены.")
    if any(not service.is_active for service in services):
        raise ConflictError("Неактивные услуги нельзя добавлять в заявку.")
    return services


def estimate_lines(services: Iterable[ServiceType]) -> tuple[EstimateLine, ...]:
    return tuple(EstimateLine(item.id, item.price_kopecks, item.version) for item in services)
