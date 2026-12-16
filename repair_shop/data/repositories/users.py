from sqlalchemy import exists, select, text

from repair_shop.data.models import Device, OrderStatusHistory, User

from .base import Repository


class UserRepository(Repository):
    async def by_email(self, email):
        return await self.session.scalar(select(User).where(User.email == email))

    async def lock_and_check_admin(self):
        await self.session.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
        return await self.session.scalar(select(exists().where(User.role == "admin")))

    async def has_dependencies(self, user_id):
        return await self.session.scalar(
            select(
                exists().where(Device.owner_id == user_id)
                | exists().where(OrderStatusHistory.actor_id == user_id)
            )
        )

    async def list_users(self, limit, offset):
        query = select(User).order_by(User.id).limit(limit).offset(offset)
        return list(await self.session.scalars(query))
