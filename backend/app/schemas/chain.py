from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import MAX_LOVELACE, Hex56


class BidCreate(BaseModel):
    """A sealed bid. Only public values: the price itself is never sent before the reveal."""

    bidder_key: str = Field(min_length=16, max_length=64)
    commitment: str = Field(min_length=64, max_length=64)
    # Ignored. Older browsers sent the plain price here, which defeated the sealing.
    bid_amount: int | None = Field(default=None, exclude=True)


class BidRevealRequest(BaseModel):
    """Open a sealed bid during the reveal window."""

    secret: str = Field(min_length=16, max_length=64, description="Bid secret from the receipt")
    amount_lovelace: int = Field(gt=0, le=MAX_LOVELACE)
    payout_key: Hex56 = Field(description="Cardano payment key hash (56 hex) to be paid to")
    # Only needed for bids placed with the old form: the ADA amount exactly as it was typed.
    amount_text: str | None = Field(default=None, max_length=40)


class BidOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    bidder_key: str
    commitment: str
    revealed_amount: int | None
    placed_at: datetime
    revealed_at: datetime | None
    payout_key: str | None = None


class ChainEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    chain: str
    tender_id: int | None
    event_type: str
    tx_hash: str | None
    payload: dict[str, Any]
    observed_at: datetime


class RelayJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    status: str
    attempts: int
    last_error: str | None
    tx_hash: str | None
    next_attempt_at: datetime
    created_at: datetime
    updated_at: datetime


class SyncResult(BaseModel):
    tender_id: int
    status: str
    actions: list[str]
