import logging

import grpc

from repair_shop.errors import ValidationError

from repair_shop.contracts import (
    REQUEST_ID_METADATA,
    pricing_pb2,
    pricing_pb2_grpc,
)
from repair_shop.contracts.pricing import (
    MAX_ESTIMATE_SERVICES,
    MAX_PROMO_CODE_LENGTH,
    EstimateLine,
    PromoRule,
)
from .quote import calculate_quote

logger = logging.getLogger("pricing")


class PricingService(pricing_pb2_grpc.PricingServiceServicer):
    async def CalculateEstimate(
        self,
        request: pricing_pb2.CalculateEstimateRequest,
        context: grpc.aio.ServicerContext,
    ) -> pricing_pb2.CalculateEstimateResponse:
        request_id = dict(context.invocation_metadata()).get(REQUEST_ID_METADATA, "-")
        if len(request.lines) > MAX_ESTIMATE_SERVICES:
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                f"Укажите от 1 до {MAX_ESTIMATE_SERVICES} услуг.",
            )
        promo = request.promo if request.HasField("promo") else None
        logger.info(
            "CalculateEstimate request_id=%r service_ids=%s promo_code=%r discount_percent=%s",
            request_id,
            [line.service_id for line in request.lines],
            promo.code[:MAX_PROMO_CODE_LENGTH] if promo is not None else None,
            promo.discount_percent if promo is not None else None,
        )

        try:
            lines = tuple(
                EstimateLine(line.service_id, line.price_kopecks, line.version)
                for line in request.lines
            )
            rule = PromoRule(promo.code, promo.discount_percent) if promo is not None else None
            estimate = calculate_quote(lines, rule)
        except ValidationError as exc:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))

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
