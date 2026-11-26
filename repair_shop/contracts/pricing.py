import re
from dataclasses import dataclass

from repair_shop.errors import ValidationError

MAX_ESTIMATE_SERVICES = 100
MAX_PROMO_CODE_LENGTH = 32
MAX_SERVICE_PRICE_KOPECKS = 2**31 - 1


def normalize_promo_code(code: str) -> str:
    if not isinstance(code, str):
        raise ValidationError("Укажите промокод строкой.")
    code = code.strip().upper()
    if (
        not 1 <= len(code) <= MAX_PROMO_CODE_LENGTH
        or re.fullmatch(r"[A-Z0-9_-]+", code) is None
    ):
        raise ValidationError("Промокод должен содержать от 1 до 32 латинских букв, цифр, дефисов или подчёркиваний.")
    return code


@dataclass(frozen=True)
class PromoRule:
    code: str
    discount_percent: int

    def __post_init__(self) -> None:
        if self.code != normalize_promo_code(self.code):
            raise ValidationError("Передайте промокод в верхнем регистре без пробелов.")
        if type(self.discount_percent) is not int or not 1 <= self.discount_percent <= 100:
            raise ValidationError("Скидка должна быть целым числом от 1 до 100 процентов.")


@dataclass(frozen=True)
class EstimateLine:
    service_id: int
    price_kopecks: int
    version: int


@dataclass(frozen=True)
class Estimate:
    lines: tuple[EstimateLine, ...]
    promo_code: str | None = None
    discount_kopecks: int = 0

    @property
    def subtotal_kopecks(self) -> int:
        return sum(line.price_kopecks for line in self.lines)

    @property
    def total_kopecks(self) -> int:
        return self.subtotal_kopecks - self.discount_kopecks
