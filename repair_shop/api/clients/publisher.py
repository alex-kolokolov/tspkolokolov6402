import asyncio
import logging
from uuid import uuid4

import aio_pika
from aio_pika.abc import AbstractRobustChannel
from aio_pika.exceptions import CONNECTION_EXCEPTIONS

from repair_shop.contracts.events import EventType, OrderEvent
from repair_shop.shared.messaging import QUEUE

logger = logging.getLogger("uvicorn.error.publisher")


def build_event(order, event_type: EventType) -> OrderEvent:
    return OrderEvent(
        id=uuid4(),
        event_type=event_type,
        order_id=order.id,
        status=order.status,
        user_id=order.device.owner_id if event_type == "order.status_changed" else None,
    )


async def publish_event(channel: AbstractRobustChannel, event: OrderEvent) -> None:
    message = aio_pika.Message(
        event.model_dump_json(exclude_none=True).encode(),
        message_id=str(event.id),
        content_type="application/json",
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
    )
    try:
        async with asyncio.timeout(5):
            await channel.ready()
            await channel.default_exchange.publish(message, routing_key=QUEUE, mandatory=True)
    except CONNECTION_EXCEPTIONS as exc:
        logger.error(
            "RabbitMQ не подтвердил публикацию event_id=%s %s order_id=%s (%s)",
            event.id,
            event.event_type,
            event.order_id,
            type(exc).__name__,
        )
        return
    logger.info(
        "API -> RabbitMQ event_id=%s %s order_id=%s", event.id, event.event_type, event.order_id
    )
