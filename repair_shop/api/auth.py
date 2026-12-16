from datetime import UTC, datetime, timedelta

import jwt

from repair_shop.api.schemas.auth import TokenResponse
from repair_shop.shared.jwt import ALGORITHM
from repair_shop.shared.settings import AuthSettings


def create_access_token(user_id: int, settings: AuthSettings) -> TokenResponse:
    now = datetime.now(UTC)
    expires = now + timedelta(minutes=settings.access_token_minutes)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "iat": int(now.timestamp()),
            "exp": int(expires.timestamp()),
            "iss": settings.issuer,
            "aud": settings.audience,
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    return TokenResponse(access_token=token, expires_in=settings.access_token_minutes * 60)
