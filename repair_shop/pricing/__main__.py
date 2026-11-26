import logging

from repair_shop.runtime import run

from .app import serve


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(name)s PID=%(process)d] %(message)s"
    )
    try:
        run(serve())
    except KeyboardInterrupt:
        pass
