import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.data.models import User
from repair_shop.data.repositories.users import UserRepository
from repair_shop.errors import ConflictError, PermissionDenied
from repair_shop.security import DUMMY_PASSWORD_HASH, hash_password, verify_password

from .permissions import require_actor
from .validation import check_page, clean_email, clean_text


class UserService:
    def __init__(self, session: AsyncSession):
        self.repo = UserRepository(session)

    async def register_client(self, email, full_name, password):
        return await self.repo.add(
            User(
                email=clean_email(email),
                full_name=clean_text(full_name, "Имя", 2, 100),
                password_hash=await asyncio.to_thread(hash_password, password),
                role="client",
            )
        )

    async def bootstrap_admin(self, email, full_name, password):
        if await self.repo.lock_and_check_admin():
            raise ConflictError(
                "Администратор уже создан. Используйте существующую учётную запись."
            )
        return await self.repo.add(
            User(
                email=clean_email(email),
                full_name=clean_text(full_name, "Имя", 2, 100),
                password_hash=await asyncio.to_thread(hash_password, password),
                role="admin",
            )
        )

    async def authenticate(self, email, password):
        user = await self.repo.by_email(clean_email(email))
        # Проверка хеша выполняется и для неизвестного email.
        encoded = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
        matches = await asyncio.to_thread(verify_password, password, encoded)
        if user is None or not matches:
            raise PermissionDenied("Неверный email или пароль.")
        return user

    async def appoint_technician(self, actor_id, user_id):
        await require_actor(self.repo, actor_id, {"admin"})
        user = await self.repo.get(User, user_id, lock=True)
        if user.role == "admin":
            raise ConflictError("Роль администратора нельзя изменить назначением мастера.")
        return await self.repo.update(user, role="technician")

    async def get_user(self, actor_id, user_id):
        actor = await require_actor(self.repo, actor_id)
        if actor.id == user_id:
            return actor
        if actor.role != "admin":
            raise PermissionDenied("Доступен только собственный профиль.")
        return await self.repo.get(User, user_id)

    async def list_users(self, actor_id, *, limit=50, offset=0):
        await require_actor(self.repo, actor_id, {"admin"})
        check_page(limit, offset)
        return await self.repo.list_users(limit, offset)

    async def update_user(self, actor_id, user_id, *, email=None, full_name=None, password=None):
        await self.get_user(actor_id, user_id)
        user = await self.repo.get(User, user_id, lock=True)
        changes = {}
        if email is not None:
            changes["email"] = clean_email(email)
        if full_name is not None:
            changes["full_name"] = clean_text(full_name, "Имя", 2, 100)
        if password is not None:
            changes["password_hash"] = await asyncio.to_thread(hash_password, password)
        return await self.repo.update(user, **changes)

    async def delete_user(self, actor_id, user_id):
        await self.get_user(actor_id, user_id)
        user = await self.repo.get(User, user_id, lock=True)
        if user.role == "admin":
            raise ConflictError("Удаление администратора в первой версии не предусмотрено.")
        if await self.repo.has_dependencies(user_id):
            raise ConflictError("Пользователь связан с устройствами или историей заявок.")
        await self.repo.delete(user)
