import logging

import grpc
from dotenv import load_dotenv

from repair_shop.contracts import grpc_address, pricing_pb2_grpc
from repair_shop.data.db import Database

from .service import PricingService

logger = logging.getLogger("pricing")


async def serve() -> None:
    load_dotenv()
    address = grpc_address()
    db = Database()
    server = grpc.aio.server()
    try:
        pricing_pb2_grpc.add_PricingServiceServicer_to_server(PricingService(db), server)
        port = server.add_insecure_port(address)
        await server.start()
        logger.info("PricingService слушает %s (порт %d)", address, port)
        await server.wait_for_termination()
    finally:
        await server.stop(5)
        await db.close()
