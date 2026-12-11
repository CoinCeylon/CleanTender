"""Private qualification records; neither public bid rows nor public events expose identity."""
from datetime import UTC, datetime
from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base

class Qualification(Base):
    __tablename__ = 'supplier_qualifications'
    __table_args__ = (UniqueConstraint('tender_id','vendor_id',name='uq_supplier_qualification'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey('tenders.id',ondelete='CASCADE'),index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    declaration: Mapped[str] = mapped_column(Text)
    conflict_declaration: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20),default='pending')
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=lambda:datetime.now(UTC))
    reviewed_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True),nullable=True)
    reviewer_id: Mapped[int|None] = mapped_column(ForeignKey('users.id'),nullable=True)
    review_note: Mapped[str|None] = mapped_column(Text,nullable=True)
