# Import every model here so Alembic sees it.
from app.models.bid_index import BidIndex  # noqa: F401
from app.models.chain_event import ChainEvent  # noqa: F401
from app.models.document import Document  # noqa: F401
from app.models.midnight_job import MidnightJob  # noqa: F401
from app.models.milestone import Milestone  # noqa: F401
from app.models.relay_job import RelayJob  # noqa: F401
from app.models.tender import Tender  # noqa: F401
from app.models.account_audit import AccountAudit  # noqa: F401
from app.models.user import User  # noqa: F401

from app.models.delivery import Delivery, ContractIssue  # noqa: F401

from app.models.nexus import Notification, BusinessProfile, ContractMessage, LoginLimit  # noqa: F401
from app.models.nexus import DeliveryAttachment, MilestoneSchedule  # noqa: F401
from app.models.apex import TenderBookmark, TenderQuestion, TenderVisit  # noqa: F401

from app.models.integrity import Qualification  # noqa: F401
