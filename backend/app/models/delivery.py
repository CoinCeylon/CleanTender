from datetime import datetime, UTC
from sqlalchemy import ForeignKey, Text, String, DateTime, LargeBinary, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base

class Delivery(Base):
    __tablename__ = 'deliveries'
    id: Mapped[int] = mapped_column(primary_key=True)
    milestone_id: Mapped[int] = mapped_column(ForeignKey('milestones.id', ondelete='CASCADE'), index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    summary: Mapped[str] = mapped_column(Text)
    filename: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    status: Mapped[str] = mapped_column(String(20), default='submitted')
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)

class ContractIssue(Base):
    __tablename__ = 'contract_issues'
    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'), index=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default='open')
    formal_dispute: Mapped[bool] = mapped_column(default=False, server_default='false')
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
