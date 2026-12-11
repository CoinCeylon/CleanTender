from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.milestone import Milestone


def utcnow() -> datetime:
    return datetime.now(UTC)


class Tender(Base):
    __tablename__ = "tenders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','open','reveal','awarded','completed','cancelled')",
            name="ck_tenders_status",
        ),
        CheckConstraint("reveal_end > bidding_end", name="ck_tenders_reveal_after_bidding"),
        CheckConstraint("budget_lovelace > 0", name="ck_tenders_budget_positive"),
        Index("ix_tenders_status", "status"),
        Index("ix_tenders_category", "category"),
        Index("ix_tenders_bidding_end_open", "bidding_end", postgresql_where=text("status = 'open'")),
        Index("ix_tenders_reveal_end_reveal", "reveal_end", postgresql_where=text("status = 'reveal'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    integrity_policy: Mapped[bool] = mapped_column(default=False, server_default="false")
    qualification_requirements: Mapped[str] = mapped_column(Text, default="", server_default="")
    category: Mapped[str] = mapped_column(String(80), default="general")
    budget_lovelace: Mapped[int] = mapped_column(BigInteger)
    bidding_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reveal_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # draft -> open -> reveal -> awarded -> completed (or cancelled)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    escrow_version: Mapped[int] = mapped_column(default=1, server_default="1")
    escrow_tx: Mapped[str | None] = mapped_column(String(64), nullable=True)
    midnight_contract: Mapped[str | None] = mapped_column(String(64), nullable=True)
    winner_bidder_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    winning_vendor_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    winner_payout_key: Mapped[str | None] = mapped_column(String(56), nullable=True)
    winning_bid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow
    )
    buyer_key_hash: Mapped[str | None] = mapped_column(String(56), nullable=True)
    creator_id: Mapped[int | None] = mapped_column(nullable=True)
    assigned_auditor_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    auditor_key_hash: Mapped[str | None] = mapped_column(String(56), nullable=True)
    awarded_tx: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow
    )

    milestones: Mapped[list["Milestone"]] = relationship(
        "Milestone",
        back_populates="tender",
        order_by="Milestone.position",
        cascade="all, delete-orphan",
        lazy="select",
    )
