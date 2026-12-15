from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

password_hash = PasswordHash.recommended()
dummy_hash = password_hash.hash(token_urlsafe(32))
ISSUER = "ai-smart-learning-tutor"


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def access_token(user_id: UUID, session_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(user_id), "sid": str(session_id), "iss": ISSUER,
         "iat": now, "exp": now + timedelta(minutes=settings.access_token_ttl_minutes)},
        settings.signing_key,
        algorithm="HS256",
    )


def read_access_token(token: str) -> tuple[UUID, UUID]:
    claims = jwt.decode(
        token, settings.signing_key, algorithms=["HS256"], issuer=ISSUER,
        options={"require": ["sub", "sid", "iss", "iat", "exp"]},
    )
    return UUID(claims["sub"]), UUID(claims["sid"])


VIDEO_GRANT_SECONDS = 3600


def video_grant(user_id: UUID, session_id: UUID, video_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": str(user_id), "sid": str(session_id), "video": str(video_id), "iss": ISSUER,
         "aud": "video-playback", "iat": now, "exp": now + timedelta(seconds=VIDEO_GRANT_SECONDS)},
        settings.signing_key, algorithm="HS256",
    )


def read_video_grant(token: str, video_id: UUID) -> tuple[UUID, UUID]:
    claims = jwt.decode(
        token, settings.signing_key, algorithms=["HS256"], issuer=ISSUER, audience="video-playback",
        options={"require": ["sub", "sid", "video", "iss", "aud", "iat", "exp"]},
    )
    if claims["video"] != str(video_id):
        raise ValueError("Video grant does not match the requested file.")
    return UUID(claims["sub"]), UUID(claims["sid"])
