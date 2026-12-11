from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class BidIndex(Base):
    """Public fields plus restricted account association; never expose vendor_id in bid schemas."""

    __tablename__ = "bids_index"
    __table_args__ = (
        UniqueConstraint("tender_id", "bidder_key", name="uq_bids_index_tender_bidder"),
        Index("ix_bids_index_tender_id", "tender_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    bidder_key: Mapped[str] = mapped_column(String(64))
    commitment: Mapped[str] = mapped_column(String(64))
    revealed_amount: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Cardano payment key hash (56 hex) the vendor wants to be paid to; set at reveal.
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    identity_reveal_verified: Mapped[bool] = mapped_column(default=False, server_default="false")
    payout_key: Mapped[str | None] = mapped_column(String(56), nullable=True)
