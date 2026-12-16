import jwt

from .settings import AuthSettings

ALGORITHM = "HS256"


def token_identity(token: str, settings: AuthSettings) -> tuple[int, int]:
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[ALGORITHM],
        audience=settings.audience,
        issuer=settings.issuer,
        options={"require": ["sub", "iat", "exp", "iss", "aud"], "strict_aud": True},
    )
    subject = claims["sub"]
    if (
        not isinstance(subject, str)
        or not subject.isascii()
        or not subject.isdecimal()
        or len(subject) > 19
    ):
        raise jwt.InvalidTokenError("Некорректный subject.")
    user_id = int(subject)
    if not 1 <= user_id <= 2**63 - 1 or str(user_id) != subject:
        raise jwt.InvalidTokenError("Некорректный ID пользователя.")
    return user_id, int(claims["exp"])


def decode_access_token(token: str, settings: AuthSettings) -> int:
    user_id, _ = token_identity(token, settings)
    return user_id
