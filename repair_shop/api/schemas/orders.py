from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PositiveID = Annotated[int, Field(gt=0, le=2**63 - 1, strict=True)]
Money = Annotated[int, Field(ge=0, le=2**63 - 1, strict=True)]
OrderStatus = Literal[
    "new", "diagnostics", "in_progress", "ready", "completed", "cancelled"
]


class EstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service_ids: list[PositiveID] = Field(min_length=1, max_length=100)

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

    lines: list[EstimateLine] = Field(min_length=1, max_length=100)
    total_kopecks: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def consistent_lines(self):
        ids = [line.service_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("ID услуг в расчёте не должны повторяться.")
        if self.total_kopecks != sum(line.price_kopecks for line in self.lines):
            raise ValueError("Итог расчёта не совпадает с суммой строк.")
        return self


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: PositiveID
    problem_description: str = Field(min_length=10, max_length=3000)
    estimate: EstimateRead


class OrderPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    problem_description: str = Field(min_length=10, max_length=3000)


class OrderServicesReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimate: EstimateRead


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
