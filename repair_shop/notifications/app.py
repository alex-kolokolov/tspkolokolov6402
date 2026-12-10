import asyncio
import logging
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import aio_pika
import jwt
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from repair_shop.api.schemas.users import UserRead
from repair_shop.api.security import token_identity
from repair_shop.api.settings import AuthSettings
from repair_shop.notifications.events import QUEUE, OrderEvent, rabbitmq_url

logger = logging.getLogger("uvicorn.error.notifications")

STATUS_TEXT = {
    "new": "новая", "diagnostics": "диагностика", "in_progress": "в ремонте",
    "ready": "готова к выдаче", "completed": "завершена", "cancelled": "отменена",
}


def get_role(token):
    api_url = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
    request = Request(f"{api_url}/users/me", headers={"Authorization": f"Bearer {token}"})
    with urlopen(request, timeout=3) as response:
        return UserRead.model_validate_json(response.read()).role


async def deliver(socket, notification):
    try:
        await asyncio.wait_for(socket.send_json(notification), timeout=3)
    except (TimeoutError, WebSocketDisconnect, OSError, RuntimeError):
        return False
    return True


class Subscribers:
    def __init__(self):
        self.by_user = defaultdict(set)
        self.technicians = {}

    def add(self, user_id, socket, role):
        self.by_user[user_id].add(socket)
        if role == "technician":
            self.technicians[socket] = user_id

    def discard(self, user_id, socket):
        self.technicians.pop(socket, None)
        sockets = self.by_user.get(user_id)
        if sockets:
            sockets.discard(socket)
            if not sockets:
                del self.by_user[user_id]

    async def consume(self, message):
        async with message.process(requeue=True):
            try:
                event = OrderEvent.model_validate_json(message.body)
            except ValidationError:
                logger.warning("Пропущено некорректное событие RabbitMQ")
                return
            notification = {
                "event_id": event.id, "event_type": event.event_type,
                "order_id": event.order_id, "status": event.status,
            }
            if event.event_type == "order.status_changed":
                notification["text"] = f"Заявка №{event.order_id}. Новый статус — {STATUS_TEXT[event.status]}."
            else:
                notification["text"] = f"Поступила новая заявка №{event.order_id}."
            if event.user_id is None:
                recipients = tuple(self.technicians.items())
                target = "role=technician"
            else:
                # Адресные события о создании из старой версии тоже идут только мастерам.
                recipients = tuple(
                    (ws, event.user_id) for ws in self.by_user.get(event.user_id, ())
                    if event.event_type == "order.status_changed" or ws in self.technicians
                )
                target = f"user_id={event.user_id}"
            sent = await asyncio.gather(*(deliver(ws, notification) for ws, _ in recipients))
            for (ws, user_id), ok in zip(recipients, sent):
                if not ok:
                    self.discard(user_id, ws)
            logger.info("RabbitMQ -> WebSocket event_id=%s order_id=%s %s доставлено=%s",
                        event.id, event.order_id, target, sum(sent))


@asynccontextmanager
async def lifespan(app):
    load_dotenv()
    app.state.auth = AuthSettings.from_env()
    app.state.subscribers = Subscribers()
    async with await aio_pika.connect_robust(rabbitmq_url()) as connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(QUEUE, durable=True)
        await queue.consume(app.state.subscribers.consume)
        logger.info("Notification Service слушает очередь %s", QUEUE)
        yield


app = FastAPI(title="Repair Shop Notifications", lifespan=lifespan)


@app.websocket("/ws")
async def notifications(socket: WebSocket):
    scheme, _, token = socket.headers.get("authorization", "").partition(" ")
    try:
        if scheme.lower() != "bearer":
            raise jwt.InvalidTokenError()
        user_id, expires = token_identity(token, socket.app.state.auth)
    except jwt.InvalidTokenError:
        await socket.close(code=1008)
        return
    try:
        role = await asyncio.to_thread(get_role, token)
    except (OSError, ValueError) as exc:
        if isinstance(exc, HTTPError) and exc.code in (401, 403):
            await socket.close(code=1008)
        else:
            logger.warning("API профиля недоступен (%s)", type(exc).__name__)
            await socket.close(code=1013)
        return
    if expires <= time.time():
        await socket.close(code=1008)
        return
    await socket.accept()
    subscribers = socket.app.state.subscribers
    subscribers.add(user_id, socket, role)
    logger.info("WebSocket подключён user_id=%s role=%s", user_id, role)
    try:
        async with asyncio.timeout(max(0, expires - time.time())):
            while (await socket.receive())["type"] != "websocket.disconnect":
                pass
    except TimeoutError:
        await socket.close(code=1008, reason="JWT expired")
    finally:
        subscribers.discard(user_id, socket)
