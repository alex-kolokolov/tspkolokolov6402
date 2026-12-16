from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, PositiveInt, model_validator

OrderStatus = Literal["new", "diagnostics", "in_progress", "ready", "completed", "cancelled"]


EventType = Literal["order.created", "order.status_changed"]


class OrderEvent(BaseModel):
    model_config = ConfigDict(strict=True)

    id: UUID | PositiveInt
    event_type: EventType
    user_id: PositiveInt | None = None
    order_id: PositiveInt
    status: OrderStatus

    @model_validator(mode="after")
    def require_status_recipient(self):
        if self.event_type == "order.status_changed" and self.user_id is None:
            raise ValueError("Для смены статуса нужен ID владельца.")
        return self
