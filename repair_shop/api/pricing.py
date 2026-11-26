import logging
import os
from uuid import uuid4

import grpc
from fastapi import HTTPException

from repair_shop.contracts import REQUEST_ID_METADATA, pricing_pb2
from repair_shop.contracts.pricing import Estimate, EstimateLine, PromoRule
from repair_shop.contracts.pricing_pb2_grpc import PricingServiceStub

logger = logging.getLogger("uvicorn.error.pricing")
PRICING_TIMEOUT_SECONDS = 3
PRICING_SERVICE_ERRORS = {
    grpc.StatusCode.UNAVAILABLE: (503, "Сервис расчёта стоимости недоступен."),
    grpc.StatusCode.DEADLINE_EXCEEDED: (504, "Истекло время ожидания расчёта стоимости."),
}


class PricingClient:
    def __init__(self, channel: grpc.aio.Channel):
        self.stub = PricingServiceStub(channel)

    async def calculate(
        self, lines: tuple[EstimateLine, ...], promo: PromoRule | None
    ) -> Estimate:
        request_id = uuid4().hex
        promo_code = promo.code if promo is not None else None
        logger.info(
            "FastAPI PID=%d -> CalculateEstimate request_id=%s service_ids=%s promo_code=%r discount_percent=%s",
            os.getpid(),
            request_id,
            [line.service_id for line in lines],
            promo_code,
            promo.discount_percent if promo is not None else None,
        )
        request = pricing_pb2.CalculateEstimateRequest(
            lines=[
                pricing_pb2.EstimateLine(
                    service_id=line.service_id,
                    price_kopecks=line.price_kopecks,
                    version=line.version,
                )
                for line in lines
            ],
        )
        if promo is not None:
            request.promo.code = promo.code
            request.promo.discount_percent = promo.discount_percent
        try:
            response = await self.stub.CalculateEstimate(
                request,
                timeout=PRICING_TIMEOUT_SECONDS,
                metadata=((REQUEST_ID_METADATA, request_id),),
            )
        except grpc.aio.AioRpcError as exc:
            code = exc.code()
            logger.warning("CalculateEstimate request_id=%s status=%s", request_id, code.name)
            if code == grpc.StatusCode.INVALID_ARGUMENT:
                raise HTTPException(422, exc.details()) from exc
            status, detail = PRICING_SERVICE_ERRORS.get(
                code, (502, "Ошибка сервиса расчёта стоимости.")
            )
            raise HTTPException(status, detail) from exc

        estimate = Estimate(
            lines=tuple(
                EstimateLine(line.service_id, line.price_kopecks, line.version)
                for line in response.lines
            ),
            promo_code=response.promo_code if response.HasField("promo_code") else None,
            discount_kopecks=response.discount_kopecks,
        )
        if (
            estimate.lines != lines
            or estimate.promo_code != promo_code
            or not 0 <= estimate.discount_kopecks <= estimate.subtotal_kopecks
            or (estimate.promo_code is None and estimate.discount_kopecks != 0)
            or estimate.subtotal_kopecks != response.subtotal_kopecks
            or estimate.total_kopecks != response.total_kopecks
        ):
            logger.error("Некорректный расчёт request_id=%s", request_id)
            raise HTTPException(502, "Сервис вернул некорректный расчёт.")

        logger.info(
            "CalculateEstimate -> FastAPI request_id=%s discount_kopecks=%d total_kopecks=%d",
            request_id,
            estimate.discount_kopecks,
            estimate.total_kopecks,
        )
        return estimate
