from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeviceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_type: Literal["phone", "tablet", "computer"]
    manufacturer: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=100)
    serial_number: str | None = Field(default=None, min_length=1, max_length=100)


class DevicePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manufacturer: str | None = Field(default=None, min_length=1, max_length=80)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    serial_number: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("Укажите хотя бы одно изменяемое поле.")
        for name in ("manufacturer", "model"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} не может быть null.")
        return self


class DeviceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    device_type: Literal["phone", "tablet", "computer"]
    manufacturer: str
    model: str
    serial_number: str | None
    created_at: datetime
