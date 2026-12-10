import argparse
import asyncio
from collections import deque
from getpass import getpass
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

DEMO_PASSWORD = "DemoPassword123!"
DEMO_ACCOUNTS = {
    "1": "master@demo.local",
    "2": "client@demo.local",
}


def login(email, password):
    url = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
    credentials = {"email": email, "password": password}
    request = Request(
        f"{url}/login",
        data=json.dumps(credentials).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)["access_token"]


async def listen(email, password):
    seen = deque(maxlen=1024)
    url = os.getenv("NOTIFICATION_WS_URL", "ws://127.0.0.1:8001/ws")
    while True:
        try:
            token = await asyncio.to_thread(login, email, password)
            async with connect(
                url, additional_headers={"Authorization": f"Bearer {token}"}, proxy=None
            ) as socket:
                print("WebSocket подключён, ожидаю уведомления.", flush=True)
                async for raw in socket:
                    event = json.loads(raw)
                    if event["event_id"] not in seen:
                        seen.append(event["event_id"])
                        print(f"event_id={event['event_id']} {event['text']}", flush=True)
        except (OSError, WebSocketException) as exc:
            if isinstance(exc, HTTPError) and exc.code == 401:
                raise
            print(f"Соединение прервано ({exc}), повтор через 2 с.", flush=True)
        await asyncio.sleep(2)


def choose_credentials():
    print("1. Мастер (master@demo.local)")
    print("2. Клиент (client@demo.local)")
    print("3. Ввести email и пароль")
    while True:
        choice = input("Выберите учётную запись [1–3]: ").strip()
        if choice in DEMO_ACCOUNTS:
            return DEMO_ACCOUNTS[choice], DEMO_PASSWORD
        if choice == "3":
            return input("Email: ").strip(), getpass("Пароль: ")
        print("Введите 1, 2 или 3.")


def main():
    parser = argparse.ArgumentParser(description="Консольный клиент уведомлений мастерской.")
    parser.add_argument("--interactive", action="store_true", help="Выбрать аккаунт или войти вручную.")
    args = parser.parse_args()
    load_dotenv()
    while True:
        if args.interactive:
            email, password = choose_credentials()
        else:
            email = os.getenv("CLIENT_EMAIL", DEMO_ACCOUNTS["1"])
            password = os.getenv("CLIENT_PASSWORD", DEMO_PASSWORD)
        try:
            asyncio.run(listen(email, password))
            return 0
        except HTTPError as exc:
            if exc.code != 401:
                raise
            print("Неверный email или пароль.", flush=True)
            if not args.interactive:
                return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        pass
