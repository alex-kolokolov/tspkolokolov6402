from repair_shop.contracts.pricing import (
    MAX_ESTIMATE_SERVICES,
    Estimate,
    EstimateLine,
    PromoRule,
    normalize_promo_code,
)
from repair_shop.data.repositories.catalog import CatalogRepository
from repair_shop.errors import ValidationError
from repair_shop.services.catalog import selected_lines


def calculate_quote(lines: tuple[EstimateLine, ...], promo: PromoRule | None) -> Estimate:
    if not 1 <= len(lines) <= MAX_ESTIMATE_SERVICES:
        raise ValidationError(f"Укажите от 1 до {MAX_ESTIMATE_SERVICES} услуг.")
    if any(line.service_id <= 0 or line.version <= 0 or line.price_kopecks < 0 for line in lines):
        raise ValidationError("Проверьте ID услуг, цены и версии в расчёте.")
    if len({line.service_id for line in lines}) != len(lines):
        raise ValidationError("ID услуг не должны повторяться.")

    subtotal = sum(line.price_kopecks for line in lines)
    if subtotal > 2**63 - 1:
        raise ValidationError("Сумма услуг превышает предел int64.")

    lines = tuple(sorted(lines, key=lambda line: line.service_id))
    if promo is None:
        return Estimate(lines)
    discount = subtotal * promo.discount_percent // 100
    return Estimate(lines, promo_code=promo.code, discount_kopecks=discount)


async def quote_from_catalog(session, service_ids, promo_code=None):
    repo = CatalogRepository(session)
    lines = await selected_lines(repo, service_ids)
    rule = None
    if promo_code is not None:
        promo = await repo.promo(normalize_promo_code(promo_code))
        if promo is None or not promo.is_active:
            raise ValidationError("Промокод недействителен.")
        rule = PromoRule(promo.code, promo.discount_percent)
    return calculate_quote(lines, rule)
