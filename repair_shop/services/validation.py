from repair_shop.contracts.pricing import MAX_SERVICE_PRICE_KOPECKS
from repair_shop.errors import ValidationError


def clean_text(value, label, minimum, maximum):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ValidationError(f"{label}: требуется от {minimum} до {maximum} символов.")
    return value.strip()


def clean_email(value):
    value = clean_text(value, "Email", 3, 254).lower()
    if value.count("@") != 1 or not all(value.split("@")) or any(c.isspace() for c in value):
        raise ValidationError("Некорректный email.")
    return value


def money(value):
    if type(value) is not int or not 0 <= value <= MAX_SERVICE_PRICE_KOPECKS:
        raise ValidationError(
            f"Цена должна быть целым числом от 0 до {MAX_SERVICE_PRICE_KOPECKS} копеек."
        )
    return value


def check_page(limit, offset):
    if type(limit) is not int or type(offset) is not int or (not 1 <= limit <= 100) or (offset < 0):
        raise ValidationError("limit: 1–100, offset: неотрицательное целое число.")
