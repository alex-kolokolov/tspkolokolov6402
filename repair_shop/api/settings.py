from dataclasses import dataclass, field
import os


@dataclass(frozen=True)
class AuthSettings:
    jwt_secret: str = field(repr=False)
    issuer: str = "repair-shop-api"
    audience: str = "repair-shop-clients"
    access_token_minutes: int = 30

    @classmethod
    def from_env(cls):
        secret = os.getenv("JWT_SECRET_KEY", "").strip()
        if len(secret.encode("utf-8")) < 32:
            raise RuntimeError(
                "JWT_SECRET_KEY: требуется секрет длиной не менее 32 байт."
            )
        minutes = int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "30"))
        issuer = os.getenv("JWT_ISSUER", "repair-shop-api").strip()
        audience = os.getenv("JWT_AUDIENCE", "repair-shop-clients").strip()
        if not 1 <= minutes <= 1440 or not issuer or not audience:
            raise RuntimeError(
                "Некорректные настройки срока действия или издателя JWT."
            )
        return cls(secret, issuer, audience, minutes)
