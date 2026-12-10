import asyncio
import logging

import aio_pika
from sqlalchemy import select

from repair_shop.data.models import PendingNotification
from repair_shop.notifications.events import QUEUE, EventType, OrderEvent, rabbitmq_url

logger = logging.getLogger("uvicorn.error.publisher")


def record_event(session, order, event_type: EventType, *, user_id: int | None = None):
    session.add(
        PendingNotification(
            event_type=event_type,
            user_id=user_id,
            order_id=order.id,
            status=order.status,
        )
    )


async def publish_one(database, exchange):
    async with database.transaction() as session:
        row = await session.scalar(
            select(PendingNotification).order_by(PendingNotification.id)
            .limit(1).with_for_update()
        )
        if row is None:
            return False
        event = OrderEvent.model_validate(row)
        await exchange.publish(
            aio_pika.Message(
                event.model_dump_json(exclude_none=True).encode(), message_id=str(event.id),
                content_type="application/json", delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ),
            routing_key=QUEUE, mandatory=True, timeout=5,
        )
        await session.delete(row)
    logger.info("API -> RabbitMQ event_id=%s %s order_id=%s", event.id, event.event_type, event.order_id)
    return True


async def publish_pending(database):
    while True:
        try:
            async with await aio_pika.connect(rabbitmq_url(), timeout=5) as connection:
                channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
                await channel.declare_queue(QUEUE, durable=True)
                while True:
                    if not await publish_one(database, channel.default_exchange):
                        await asyncio.sleep(0.5)
        except Exception as exc:
            logger.warning("Отправка в RabbitMQ прервана (%s), повтор через 3 с", type(exc).__name__)
            await asyncio.sleep(3)
