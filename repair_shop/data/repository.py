"""Внутренние ORM-операции. Проверка прав находится в Workshop.

Репозиторий не предназначен для вызова напрямую из будущего сетевого API.
Он использует переданную сессию и никогда не завершает транзакцию.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import NotFoundError


class Repository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, model, entity_id, *, lock=False):
        query = select(model).where(model.id == entity_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        entity = await self.session.scalar(query)
        if entity is None:
            raise NotFoundError(f"{model.__name__} #{entity_id} не найден.")
        return entity

    async def add(self, entity):
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def update(self, entity, **changes):
        for field, value in changes.items():
            setattr(entity, field, value)
        await self.session.flush()
        return entity

    async def delete(self, entity):
        await self.session.delete(entity)
        await self.session.flush()
