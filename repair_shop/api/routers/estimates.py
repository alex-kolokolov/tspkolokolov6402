from fastapi import APIRouter

from repair_shop.api.dependencies import ActorId, EstimateServiceDep
from repair_shop.api.schemas.orders import EstimateRead, EstimateRequest

router = APIRouter(prefix="/estimates", tags=["estimates"])


@router.post("", response_model=EstimateRead)
async def calculate_estimate(
    data: EstimateRequest,
    actor_id: ActorId,
    estimate_service: EstimateServiceDep,
):
    estimate = await estimate_service.calculate_estimate(
        actor_id, data.service_ids, data.promo_code
    )
    return EstimateRead.model_validate(estimate)
