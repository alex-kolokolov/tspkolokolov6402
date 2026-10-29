"""Общий event loop для async psycopg, CLI и Uvicorn на Windows."""

import asyncio
import sys


def event_loop_factory():
    if sys.platform == "win32":
        loop = asyncio.SelectorEventLoop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    return loop


def run(coroutine):
    with asyncio.Runner(loop_factory=event_loop_factory) as runner:
        return runner.run(coroutine)
