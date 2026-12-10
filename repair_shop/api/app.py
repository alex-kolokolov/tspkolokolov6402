import asyncio
from contextlib import asynccontextmanager, suppress

import grpc
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from repair_shop.api.pricing import PricingClient
from repair_shop.api.notification_publisher import publish_pending
from repair_shop.api.routers.auth import router as auth_router
from repair_shop.api.routers.devices import router as devices_router
from repair_shop.api.routers.services import router as services_router
from repair_shop.api.routers.users import router as users_router
from repair_shop.api.routers.estimates import router as estimates_router
from repair_shop.api.routers.orders import router as orders_router
from repair_shop.api.routers.promos import router as promos_router
from repair_shop.data.db import Database, ROOT
from repair_shop.api.settings import AuthSettings
from repair_shop.errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from repair_shop.contracts import grpc_address


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(ROOT / ".env")
    app.state.auth_settings = AuthSettings.from_env()
    database = Database()
    app.state.database = database
    try:
        async with grpc.aio.insecure_channel(grpc_address()) as pricing_channel:
            app.state.pricing = PricingClient(pricing_channel)
            publisher = asyncio.create_task(publish_pending(database))
            try:
                yield
            finally:
                publisher.cancel()
                with suppress(asyncio.CancelledError):
                    await publisher
    finally:
        await database.close()


app = FastAPI(title="Repair Shop API", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(devices_router)
app.include_router(services_router)
app.include_router(estimates_router)
app.include_router(orders_router)
app.include_router(promos_router)


@app.exception_handler(ConflictError)
async def conflict_handler(request: Request, exc: ConflictError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(ValidationError)
async def validation_handler(request: Request, exc: ValidationError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(OperationalError)
async def database_unavailable_handler(request: Request, exc: OperationalError):
    return JSONResponse(
        status_code=503,
        content={"detail": "База данных недоступна"},
    )


@app.exception_handler(NotFoundError)
async def not_found_handler(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(PermissionDenied)
async def permission_handler(request: Request, exc: PermissionDenied):
    return JSONResponse(status_code=403, content={"detail": str(exc)})
