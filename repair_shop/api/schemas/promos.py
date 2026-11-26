from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from repair_shop.contracts.pricing import MAX_PROMO_CODE_LENGTH

PromoCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, min_length=1, max_length=MAX_PROMO_CODE_LENGTH
    ),
]


class PromoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: PromoCode
    discount_percent: int = Field(ge=1, le=100, strict=True)


class PromoRead(PromoCreate):
    model_config = ConfigDict(from_attributes=True)

    is_active: bool
