from time import monotonic
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.chat import AIUsageLog
from app.services.ai_providers import Provider


def record(db: Session, owner_id: UUID, operation: str, source: Provider, started: float,
           error_code: str | None = None, input_tokens: int | None = None, output_tokens: int | None = None) -> None:
    db.add(AIUsageLog(
        user_id=owner_id, operation=operation, provider=source.name, model=source.model,
        error_code=error_code, input_tokens=input_tokens, output_tokens=output_tokens,
        latency_ms=min(2_147_483_647, max(0, round((monotonic() - started) * 1000))),
    ))
    db.commit()
