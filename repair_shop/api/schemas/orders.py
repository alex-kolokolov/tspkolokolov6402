from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from repair_shop.api.schemas.promos import PromoCode
from repair_shop.contracts.pricing import MAX_ESTIMATE_SERVICES

PositiveID = Annotated[int, Field(gt=0, le=2**63 - 1, strict=True)]
Money = Annotated[int, Field(ge=0, le=2**63 - 1, strict=True)]
TotalMoney = Annotated[int, Field(ge=0, strict=True)]
OrderStatus = Literal[
    "new", "diagnostics", "in_progress", "ready", "completed", "cancelled"
]


class EstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_ids: list[PositiveID] = Field(min_length=1, max_length=MAX_ESTIMATE_SERVICES)
    promo_code: PromoCode | None = None

    @field_validator("service_ids")
    @classmethod
    def unique_services(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("ID услуг не должны повторяться.")
        return values


class EstimateLine(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    service_id: PositiveID
    price_kopecks: Money
    version: PositiveID


class EstimateRead(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    lines: list[EstimateLine] = Field(min_length=1, max_length=MAX_ESTIMATE_SERVICES)
    subtotal_kopecks: TotalMoney
    promo_code: PromoCode | None = None
    discount_kopecks: TotalMoney
    total_kopecks: TotalMoney


class OrderPricing(EstimateRequest):
    expected_total_kopecks: TotalMoney


class OrderCreate(OrderPricing):

    device_id: PositiveID
    problem_description: str = Field(min_length=10, max_length=3000)


class OrderPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    problem_description: str = Field(min_length=10, max_length=3000)


class OrderStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to_status: OrderStatus
    comment: str | None = Field(default=None, max_length=1000)


class OrderServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: PositiveID
    price_kopecks_snapshot: Money


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: PositiveID
    device_id: PositiveID
    problem_description: str
    status: OrderStatus
    created_at: datetime
    updated_at: datetime
    services: list[OrderServiceRead]
    subtotal_kopecks: TotalMoney
    promo_code: PromoCode | None
    discount_kopecks: int = Field(ge=0)
    total_kopecks: int = Field(ge=0)


class HistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: PositiveID
    order_id: PositiveID
    actor_id: PositiveID
    from_status: OrderStatus | None
    to_status: OrderStatus
    comment: str | None
    changed_at: datetime
