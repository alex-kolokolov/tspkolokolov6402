from repair_shop.data.models import User
from repair_shop.data.repositories.base import Repository
from repair_shop.errors import PermissionDenied


async def require_actor(repo: Repository, actor_id: int, roles=None) -> User:
    actor = await repo.get(User, actor_id)
    if roles is not None and actor.role not in roles:
        raise PermissionDenied("У пользователя нет прав на эту операцию.")
    return actor


async def require_owner(repo: Repository, actor_id: int, device) -> User:
    actor = await require_actor(repo, actor_id, {"client"})
    if actor.id != device.owner_id:
        raise PermissionDenied("Устройство принадлежит другому клиенту.")
    return actor
