from pydantic import BaseModel, ConfigDict, Field, model_validator

from repair_shop.contracts.pricing import MAX_SERVICE_PRICE_KOPECKS


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=5, max_length=2000)
    price_kopecks: int = Field(ge=0, le=MAX_SERVICE_PRICE_KOPECKS, strict=True)


class ServicePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    price_kopecks: int | None = Field(default=None, ge=0, le=MAX_SERVICE_PRICE_KOPECKS, strict=True)
    is_active: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("Укажите хотя бы одно изменяемое поле.")
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} не может быть null.")
        return self


class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    price_kopecks: int
    version: int
    is_active: bool
