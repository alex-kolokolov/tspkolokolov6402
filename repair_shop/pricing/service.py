import logging

import grpc
from sqlalchemy.exc import OperationalError

from repair_shop.contracts import REQUEST_ID_METADATA, pricing_pb2, pricing_pb2_grpc
from repair_shop.contracts.pricing import MAX_ESTIMATE_SERVICES, MAX_PROMO_CODE_LENGTH
from repair_shop.data.db import Database
from repair_shop.errors import ConflictError, NotFoundError, ValidationError

from .quote import quote_from_catalog

logger = logging.getLogger("pricing")


class PricingService(pricing_pb2_grpc.PricingServiceServicer):
    def __init__(self, db: Database):
        self.db = db

    async def CalculateEstimate(
        self,
        request: pricing_pb2.CalculateEstimateRequest,
        context: grpc.aio.ServicerContext,
    ) -> pricing_pb2.CalculateEstimateResponse:
        request_id = dict(context.invocation_metadata()).get(REQUEST_ID_METADATA, "-")
        ids = list(request.service_ids)
        if not 1 <= len(ids) <= MAX_ESTIMATE_SERVICES:
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                f"Укажите от 1 до {MAX_ESTIMATE_SERVICES} услуг.",
            )
        code = request.promo_code if request.HasField("promo_code") else None
        if code is not None and len(code) > MAX_PROMO_CODE_LENGTH:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Слишком длинный промокод.")
        logger.info(
            "CalculateEstimate request_id=%s service_ids=%s promo_code=%r", request_id, ids, code
        )
        try:
            async with self.db.transaction() as session:
                estimate = await quote_from_catalog(session, ids, code)
        except ValidationError as exc:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except NotFoundError as exc:
            await context.abort(grpc.StatusCode.NOT_FOUND, str(exc))
        except ConflictError as exc:
            await context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(exc))
        except OperationalError:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "Каталог услуг недоступен.")

        logger.info(
            "CalculateEstimate request_id=%r subtotal_kopecks=%d discount_kopecks=%d total_kopecks=%d",
            request_id,
            estimate.subtotal_kopecks,
            estimate.discount_kopecks,
            estimate.total_kopecks,
        )
        return pricing_pb2.CalculateEstimateResponse(
            lines=[
                pricing_pb2.EstimateLine(
                    service_id=line.service_id,
                    price_kopecks=line.price_kopecks,
                    version=line.version,
                )
                for line in estimate.lines
            ],
            subtotal_kopecks=estimate.subtotal_kopecks,
            discount_kopecks=estimate.discount_kopecks,
            total_kopecks=estimate.total_kopecks,
            promo_code=estimate.promo_code,
        )
