from fastapi import APIRouter, Depends

from repair_shop.api.dependencies import (
    get_actor_id,
    get_workshop,
)
from repair_shop.api.schemas.orders import EstimateRead, EstimateRequest
from repair_shop.service import Workshop

router = APIRouter(
    prefix="/estimates",
    tags=["estimates"],
)


@router.post("", response_model=EstimateRead)
async def calculate_estimate(
    data: EstimateRequest,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    estimate = await workshop.calculate_estimate(actor_id, data.service_ids)
    return EstimateRead.model_validate(estimate)
