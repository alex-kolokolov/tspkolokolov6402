import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator

from repair_shop.api.schemas.orders import OrderStatus

QUEUE = "repair_shop.order_notifications"
EventType = Literal["order.created", "order.status_changed"]


def rabbitmq_url():
    return os.getenv("RABBITMQ_URL", "amqp://repair_app:repair_lab_password@localhost/")


class OrderEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True, strict=True)

    id: PositiveInt
    event_type: EventType
    user_id: PositiveInt | None = None
    order_id: PositiveInt
    status: OrderStatus

    @model_validator(mode="after")
    def require_status_recipient(self):
        if self.event_type == "order.status_changed" and self.user_id is None:
            raise ValueError("Для смены статуса нужен ID владельца.")
        return self
