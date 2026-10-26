from .db import Database
from .models import Device, OrderStatusHistory, OrderService, RepairOrder


from sqlalchemy import select
from sqlalchemy.orm import selectinload

"""все статсы заказов по id девайса"""
device_id = 3
db = Database()
try:
    with db.transaction() as session:

        devices = session.scalars(
        select(Device).order_by(Device.id)
        ).all()

        for device in devices:
            print(
                device.id,
                device.manufacturer,
                device.model,
            )
        
        
        orders_with_device = (select(OrderStatusHistory.to_status)
        .join(RepairOrder, OrderStatusHistory.order_id == RepairOrder.id).
        where(RepairOrder.device_id == device_id).
        distinct().
        order_by(OrderStatusHistory.to_status))

        history = session.scalars(orders_with_device).all()

        for i in history:
            print(i)
            
finally:
    db.close()