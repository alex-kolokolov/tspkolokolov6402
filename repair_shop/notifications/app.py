import logging
from contextlib import asynccontextmanager
from functools import partial

import aio_pika
from dotenv import load_dotenv
from fastapi import FastAPI

from repair_shop.shared.messaging import QUEUE, rabbitmq_url
from repair_shop.shared.settings import AuthSettings

from .consumer import consume
from .subscribers import Subscribers
from .websocket import router

logger = logging.getLogger("uvicorn.error.notifications")


@asynccontextmanager
async def lifespan(app):
    load_dotenv()
    app.state.auth = AuthSettings.from_env()
    app.state.subscribers = Subscribers()
    async with await aio_pika.connect_robust(rabbitmq_url()) as connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(QUEUE, durable=True)
        await queue.consume(partial(consume, subscribers=app.state.subscribers))
        logger.info("Notification Service слушает очередь %s", QUEUE)
        yield


app = FastAPI(title="Repair Shop Notifications", lifespan=lifespan)
app.include_router(router)
