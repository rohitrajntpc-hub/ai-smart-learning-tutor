from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import access_token, digest, dummy_hash, password_hash
from app.models.admin import PlatformSettings, StorageDeletion
from app.models.documents import Document
from app.models.auth import AuthSession, PasswordResetToken, User, UserProfile
from app.schemas.auth import Login, ProfileUpdate, Register, SessionView, UserView


def user_view(db: Session, user_id: UUID) -> UserView:
    record = db.execute(
        select(User, UserProfile).join(UserProfile).where(User.id == user_id, User.disabled_at.is_(None))
    ).one_or_none()
    if record is None:
        raise AppError(401, "session_expired", "Please sign in again.")
    user, profile = record
    return UserView(id=user.id, email=user.email, name=profile.name,
                    language=profile.language, role=user.role)


def open_session(db: Session, user_id: UUID) -> tuple[SessionView, str]:
    raw_token = token_urlsafe(48)
    session = AuthSession(
        user_id=user_id, token_hash=digest(raw_token),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
    )
    db.add(session)
    db.flush()
    result = SessionView(access_token=access_token(user_id, session.id), user=user_view(db, user_id))
    db.commit()
    return result, raw_token


def register(db: Session, data: Register) -> tuple[SessionView, str]:
    application = db.get(PlatformSettings, 1)
    if application is not None and not application.registration_open:
        raise AppError(403, "registration_closed", "New registrations are currently closed.")
    user = User(email=data.email.casefold(), password_hash=password_hash.hash(data.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == user.email)) is not None:
            raise AppError(409, "email_in_use", "This email already has an account. Try signing in.") from error
        raise
    db.add(UserProfile(user_id=user.id, name=data.name))
    return open_session(db, user.id)


def login(db: Session, data: Login) -> tuple[SessionView, str]:
    user = db.scalar(select(User).where(User.email == data.email.casefold()).with_for_update())
    encoded = user.password_hash if user else dummy_hash
    if not password_hash.verify(data.password, encoded) or user is None or user.disabled_at is not None:
        raise AppError(401, "invalid_credentials", "The email or password is incorrect.")
    return open_session(db, user.id)


def refresh(db: Session, raw_token: str | None) -> tuple[SessionView, str]:
    now = datetime.now(UTC)
    new_token = token_urlsafe(48)
    if not raw_token or len(raw_token) > 128:
        raise AppError(401, "session_expired", "Please sign in again.")
    session = db.execute(
        update(AuthSession).where(
            AuthSession.token_hash == digest(raw_token),
            AuthSession.revoked_at.is_(None), AuthSession.expires_at > now,
        ).values(token_hash=digest(new_token)).returning(AuthSession.id, AuthSession.user_id)
    ).one_or_none()
    if session is None:
        raise AppError(401, "session_expired", "Please sign in again.")
    result = SessionView(
        access_token=access_token(session.user_id, session.id),
        user=user_view(db, session.user_id),
    )
    db.commit()
    return result, new_token


def logout(db: Session, raw_token: str | None) -> None:
    if raw_token and len(raw_token) <= 128:
        db.execute(update(AuthSession).where(AuthSession.token_hash == digest(raw_token))
                   .values(revoked_at=datetime.now(UTC)))
        db.commit()


def active_user(db: Session, user_id: UUID, sid: UUID) -> UserView:
    active = db.scalar(select(AuthSession.id).where(
        AuthSession.id == sid, AuthSession.user_id == user_id,
        AuthSession.revoked_at.is_(None), AuthSession.expires_at > datetime.now(UTC),
    ))
    if active is None:
        raise AppError(401, "session_expired", "Please sign in again.")
    return user_view(db, user_id)


def update_profile(db: Session, user_id: UUID, data: ProfileUpdate) -> UserView:
    db.execute(update(UserProfile).where(UserProfile.user_id == user_id)
               .values(name=data.name, language=data.language))
    result = user_view(db, user_id)
    db.commit()
    return result


def issue_reset(db: Session, email: str) -> str | None:
    user_id = db.scalar(select(User.id).where(User.email == email.casefold()).with_for_update())
    if user_id is None:
        return None
    now = datetime.now(UTC)
    db.execute(update(PasswordResetToken).where(
        PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)
    ).values(used_at=now))
    raw = token_urlsafe(48)
    db.add(PasswordResetToken(
        token_hash=digest(raw), user_id=user_id,
        expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
    ))
    db.commit()
    return raw


def reset_password(db: Session, raw_token: str, password: str) -> None:
    now = datetime.now(UTC)
    token_hash = digest(raw_token)
    user_id = db.scalar(select(PasswordResetToken.user_id).where(PasswordResetToken.token_hash == token_hash))
    if user_id is not None:
        db.scalar(select(User.id).where(User.id == user_id).with_for_update())
        valid = db.scalar(update(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None), PasswordResetToken.expires_at > now,
        ).values(used_at=now).returning(PasswordResetToken.user_id))
        if valid is not None:
            db.execute(update(User).where(User.id == user_id).values(password_hash=password_hash.hash(password)))
            db.execute(update(AuthSession).where(AuthSession.user_id == user_id).values(revoked_at=now))
            db.commit()
            return
    raise AppError(400, "invalid_reset", "This reset link expired or has already been used.")


def delete_account(db: Session, user_id: UUID, password: str) -> None:
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or not password_hash.verify(password, user.password_hash):
        raise AppError(403, "password_verification_failed", "The password is incorrect.")
    now = datetime.now(UTC)
    for document_id, source_type in db.execute(select(Document.id, Document.source_type).where(Document.owner_id == user_id)):
        db.add(StorageDeletion(document_id=document_id, source_type=source_type, available_at=now))
    db.delete(user)
    db.commit()
