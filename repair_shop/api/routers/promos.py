from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from repair_shop.api.dependencies import get_actor_id, get_workshop
from repair_shop.api.schemas.promos import PromoCreate, PromoRead
from repair_shop.contracts.pricing import MAX_PROMO_CODE_LENGTH
from repair_shop.service import Workshop

router = APIRouter(prefix="/promocodes", tags=["promocodes"])


@router.get("", response_model=list[PromoRead])
async def list_promo_codes(
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    promos = await workshop.list_promo_codes(actor_id, limit=limit, offset=offset)
    return [PromoRead.model_validate(promo) for promo in promos]


@router.post("", response_model=PromoRead, status_code=201)
async def create_promo_code(
    data: PromoCreate,
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    promo = await workshop.add_promo_code(actor_id, data.code, data.discount_percent)
    return PromoRead.model_validate(promo)


@router.delete("/{code}", status_code=204, response_class=Response)
async def deactivate_promo_code(
    code: Annotated[str, Path(min_length=1, max_length=MAX_PROMO_CODE_LENGTH)],
    actor_id: int = Depends(get_actor_id),
    workshop: Workshop = Depends(get_workshop, scope="function"),
):
    await workshop.deactivate_promo_code(actor_id, code)
    return Response(status_code=204)
