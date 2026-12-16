import asyncio
import json
import logging
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import jwt
from fastapi import APIRouter, WebSocket

from repair_shop.shared.jwt import token_identity

logger = logging.getLogger("uvicorn.error.notifications")
router = APIRouter()


def get_role(token):
    api_url = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
    request = Request(f"{api_url}/users/me", headers={"Authorization": f"Bearer {token}"})
    with urlopen(request, timeout=3) as response:
        profile = json.load(response)
        if not isinstance(profile, dict) or profile.get("role") not in (
            "client",
            "technician",
            "admin",
        ):
            raise ValueError("Некорректная роль")
        return profile["role"]


@router.websocket("/ws")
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
        await socket.close(code=1008)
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
