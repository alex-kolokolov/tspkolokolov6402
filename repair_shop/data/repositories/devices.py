from sqlalchemy import exists, select

from repair_shop.data.models import Device, RepairOrder

from .base import Repository


class DeviceRepository(Repository):
    async def has_orders(self, device_id):
        return await self.session.scalar(select(exists().where(RepairOrder.device_id == device_id)))

    async def list_devices(self, owner_id, limit, offset):
        query = select(Device).order_by(Device.id)
        if owner_id is not None:
            query = query.where(Device.owner_id == owner_id)
        return list(await self.session.scalars(query.limit(limit).offset(offset)))
