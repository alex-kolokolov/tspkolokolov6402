import asyncio
from collections import defaultdict

from fastapi import WebSocketDisconnect

from repair_shop.contracts.events import OrderEvent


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

    async def send(self, event: OrderEvent, notification: dict) -> int:
        recipients = []

        if event.user_id is None:
            for ws, user_id in self.technicians.items():
                recipients.append((ws, user_id))
        else:
            sockets = self.by_user.get(event.user_id, set())

            for ws in sockets:
                recipients.append((ws, event.user_id))

        tasks = []
        for ws, user_id in recipients:
            tasks.append(deliver(ws, notification))

        results = await asyncio.gather(*tasks)

        sent = 0

        for i in range(len(recipients)):
            ws, user_id = recipients[i]
            if results[i]:
                sent += 1
            else:
                self.discard(user_id, ws)

        return sent
