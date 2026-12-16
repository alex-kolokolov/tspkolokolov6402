import argparse
import json
import os
import time
from collections import deque
from getpass import getpass
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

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


def listen(email, password):
    seen = deque(maxlen=1024)
    url = "ws://127.0.0.1:8001/ws"
    while True:
        try:
            token = login(email, password)
            with connect(
                url, additional_headers={"Authorization": f"Bearer {token}"}, proxy=None
            ) as socket:
                print("WebSocket подключён, ожидаю уведомления.", flush=True)
                for raw in socket:
                    event = json.loads(raw)
                    if event["event_id"] not in seen:
                        seen.append(event["event_id"])
                        print(f"event_id={event['event_id']} {event['text']}", flush=True)
        except (OSError, WebSocketException) as exc:
            if isinstance(exc, HTTPError) and exc.code == 401:
                raise
            print(f"Соединение прервано ({exc}), повтор через 2 с.", flush=True)
        time.sleep(2)


def credentials(interactive):
    if not interactive:
        return os.getenv("CLIENT_EMAIL", DEMO_ACCOUNTS["1"]), os.getenv(
            "CLIENT_PASSWORD", DEMO_PASSWORD
        )
    choice = input("1 — мастер, 2 — клиент, Enter — свой аккаунт: ").strip()
    if choice in DEMO_ACCOUNTS:
        return DEMO_ACCOUNTS[choice], DEMO_PASSWORD
    return input("Email: ").strip(), getpass("Пароль: ")


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", action="store_true")
    interactive = parser.parse_args().interactive
    while True:
        try:
            listen(*credentials(intersactive))
        except HTTPError as exc:
            if exc.code != 401:
                raise
            print("Неверный email или пароль.")
            if not interactive:
                return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        pass
