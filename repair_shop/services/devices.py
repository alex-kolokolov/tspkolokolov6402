from sqlalchemy.ext.asyncio import AsyncSession

from repair_shop.data.models import Device
from repair_shop.data.repositories.devices import DeviceRepository
from repair_shop.errors import ConflictError, PermissionDenied, ValidationError

from .permissions import require_actor, require_owner
from .validation import check_page, clean_text

UNSET = object()


class DeviceService:
    def __init__(self, session: AsyncSession):
        self.repo = DeviceRepository(session)

    async def add_device(self, actor_id, device_type, manufacturer, model, serial_number=None):
        await require_actor(self.repo, actor_id, {"client"})
        if device_type not in {"phone", "tablet", "computer"}:
            raise ValidationError("Тип устройства: phone, tablet или computer.")
        return await self.repo.add(
            Device(
                owner_id=actor_id,
                device_type=device_type,
                manufacturer=clean_text(manufacturer, "Производитель", 1, 80),
                model=clean_text(model, "Модель", 1, 100),
                serial_number=(
                    None
                    if serial_number is None
                    else clean_text(serial_number, "Серийный номер", 1, 100)
                ),
            )
        )

    async def get_device(self, actor_id, device_id):
        actor = await require_actor(self.repo, actor_id)
        device = await self.repo.get(Device, device_id)
        if actor.role == "client" and device.owner_id != actor.id:
            raise PermissionDenied("Устройство принадлежит другому клиенту.")
        return device

    async def list_devices(self, actor_id, *, limit=50, offset=0):
        actor = await require_actor(self.repo, actor_id)
        check_page(limit, offset)
        owner_id = actor.id if actor.role == "client" else None
        return await self.repo.list_devices(owner_id, limit, offset)

    async def update_device(
        self, actor_id, device_id, *, manufacturer=None, model=None, serial_number=UNSET
    ):
        device = await self.repo.get(Device, device_id, lock=True)
        await require_owner(self.repo, actor_id, device)
        changes = {}
        for field, value, maximum in (
            ("manufacturer", manufacturer, 80),
            ("model", model, 100),
        ):
            if value is not None:
                changes[field] = clean_text(value, field, 1, maximum)
        if serial_number is not UNSET:
            changes["serial_number"] = (
                None
                if serial_number is None
                else clean_text(serial_number, "Серийный номер", 1, 100)
            )
        return await self.repo.update(device, **changes)

    async def delete_device(self, actor_id, device_id):
        device = await self.repo.get(Device, device_id, lock=True)
        await require_owner(self.repo, actor_id, device)
        if await self.repo.has_orders(device_id):
            raise ConflictError("Устройство используется в заявках и не может быть удалено.")
        await self.repo.delete(device)
