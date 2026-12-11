from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.tender import utcnow


class MidnightJob(Base):
    """A browser-sealed bid or reveal waiting to be sent to Midnight by the worker.

    payload holds {commitment} for a bid and {secret, amount, payout} for a reveal. A reveal's
    payload is wiped once the job finishes, so secrets never stay in the database.
    """

    __tablename__ = "midnight_jobs"
    __table_args__ = (
        CheckConstraint("kind IN ('bid','reveal')", name="ck_midnight_jobs_kind"),
        CheckConstraint("status IN ('pending','running','done','failed')", name="ck_midnight_jobs_status"),
        Index("ix_midnight_jobs_status_next", "status", "next_attempt_at"),
        Index("ix_midnight_jobs_bidder", "tender_id", "bidder_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    bidder_key: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow
    )
