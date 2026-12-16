import logging
import os
from uuid import uuid4

import grpc
from fastapi import HTTPException

from repair_shop.contracts import REQUEST_ID_METADATA, pricing_pb2
from repair_shop.contracts.pricing import Estimate, EstimateLine
from repair_shop.contracts.pricing_pb2_grpc import PricingServiceStub
from repair_shop.errors import ConflictError, NotFoundError, ValidationError

logger = logging.getLogger("uvicorn.error.pricing")
PRICING_TIMEOUT_SECONDS = 3
PRICING_SERVICE_ERRORS = {
    grpc.StatusCode.UNAVAILABLE: (503, "Сервис расчёта стоимости недоступен."),
    grpc.StatusCode.DEADLINE_EXCEEDED: (504, "Истекло время ожидания расчёта стоимости."),
}


class PricingClient:
    def __init__(self, channel: grpc.aio.Channel):
        self.stub = PricingServiceStub(channel)

    async def calculate(self, service_ids: list[int], promo_code: str | None) -> Estimate:
        request_id = uuid4().hex
        logger.info(
            "FastAPI PID=%d -> CalculateEstimate request_id=%s service_ids=%s promo_code=%r",
            os.getpid(),
            request_id,
            service_ids,
            promo_code,
        )
        request = pricing_pb2.CalculateEstimateRequest(
            service_ids=service_ids, promo_code=promo_code
        )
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
                raise ValidationError(exc.details()) from exc
            if code == grpc.StatusCode.NOT_FOUND:
                raise NotFoundError(exc.details()) from exc
            if code == grpc.StatusCode.FAILED_PRECONDITION:
                raise ConflictError(exc.details()) from exc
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
            [line.service_id for line in estimate.lines] != sorted(service_ids)
            or any(line.price_kopecks < 0 or line.version <= 0 for line in estimate.lines)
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
