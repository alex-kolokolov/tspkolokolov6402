"""Хеширование и проверка паролей."""

import hashlib
import hmac
import secrets

from .errors import ValidationError

ITERATIONS = 600_000
DUMMY_PASSWORD_HASH = f"pbkdf2_sha256${ITERATIONS}${'0' * 32}${'0' * 64}"


def hash_password(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValidationError("Пароль должен содержать от 8 до 128 символов.")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}"


def verify_password(password, encoded):
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, AttributeError, TypeError):
        return False
