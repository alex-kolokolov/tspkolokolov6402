import logging

from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError

from repair_shop.contracts.events import OrderEvent

from .subscribers import Subscribers

logger = logging.getLogger("uvicorn.error.notifications")

STATUS_TEXT = {
    "new": "новая",
    "diagnostics": "диагностика",
    "in_progress": "в ремонте",
    "ready": "готова к выдаче",
    "completed": "завершена",
    "cancelled": "отменена",
}


def build_notification(event: OrderEvent) -> dict:
    notification = event.model_dump(mode="json", exclude={"user_id"})
    notification["event_id"] = notification.pop("id")
    if event.event_type == "order.status_changed":
        text = f"Заявка №{event.order_id}. Новый статус — {STATUS_TEXT[event.status]}."
    else:
        text = f"Поступила новая заявка №{event.order_id}."
    return {**notification, "text": text}


async def consume(message: AbstractIncomingMessage, subscribers: Subscribers):
    async with message.process(requeue=True):
        try:
            event = OrderEvent.model_validate_json(message.body)
        except ValidationError:
            logger.warning("Пропущено некорректное событие RabbitMQ")
            return
        sent = await subscribers.send(event, build_notification(event))
        target = "role=technician" if event.user_id is None else f"user_id={event.user_id}"
        logger.info(
            "RabbitMQ -> WebSocket event_id=%s order_id=%s %s доставлено=%s",
            event.id,
            event.order_id,
            target,
            sent,
        )
