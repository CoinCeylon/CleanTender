from datetime import datetime, UTC
from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base

def now(): return datetime.now(UTC)

class Notification(Base):
    __tablename__='notifications'
    __table_args__=(UniqueConstraint('user_id','event_key',name='uq_notifications_user_event'),)
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    event_key: Mapped[str]=mapped_column(String(64))
    title: Mapped[str]=mapped_column(String(150))
    body: Mapped[str]=mapped_column(Text)
    href: Mapped[str]=mapped_column(String(240))
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    read_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class BusinessProfile(Base):
    __tablename__='business_profiles'
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),primary_key=True)
    description: Mapped[str]=mapped_column(Text,default='')
    registration: Mapped[str]=mapped_column(String(100),default='')
    contact: Mapped[str]=mapped_column(String(180),default='')
    specialty: Mapped[str]=mapped_column(String(180),default='')
    website: Mapped[str]=mapped_column(String(300),default='')

class ContractMessage(Base):
    __tablename__='contract_messages'
    id: Mapped[int]=mapped_column(primary_key=True)
    tender_id: Mapped[int]=mapped_column(ForeignKey('tenders.id'),index=True)
    author_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    body: Mapped[str]=mapped_column(Text)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class LoginLimit(Base):
    __tablename__='login_limits'
    key: Mapped[str]=mapped_column(String(64),primary_key=True)
    bucket: Mapped[int]=mapped_column(Integer,primary_key=True)
    attempts: Mapped[int]=mapped_column(Integer,default=0)

from sqlalchemy import LargeBinary
class DeliveryAttachment(Base):
    __tablename__='delivery_attachments'
    id: Mapped[int]=mapped_column(primary_key=True)
    delivery_id: Mapped[int]=mapped_column(ForeignKey('deliveries.id',ondelete='CASCADE'),index=True)
    filename: Mapped[str]=mapped_column(String(200))
    sha256: Mapped[str]=mapped_column(String(64))
    size_bytes: Mapped[int]=mapped_column(Integer)
    content: Mapped[bytes]=mapped_column(LargeBinary,deferred=True)

class MilestoneSchedule(Base):
    __tablename__='milestone_schedules'
    milestone_id: Mapped[int]=mapped_column(ForeignKey('milestones.id',ondelete='CASCADE'),primary_key=True)
    due_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
