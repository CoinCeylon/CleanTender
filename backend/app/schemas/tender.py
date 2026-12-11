from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator, computed_field

from app.schemas.common import MAX_LOVELACE, Hex56, Hex64, UtcDatetime

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class MilestoneIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_lovelace: int = Field(gt=0, le=MAX_LOVELACE)


class TenderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    description: str = Field(default="", max_length=20000)
    qualification_requirements: str = Field(default="", max_length=12000)
    category: Category = "general"
    budget_lovelace: int = Field(gt=0, le=MAX_LOVELACE)
    bidding_end: UtcDatetime
    reveal_end: UtcDatetime
    buyer_key_hash: Hex56 | None = None
    auditor_key_hash: Hex56 | None = None
    milestones: list[MilestoneIn] = Field(min_length=1, max_length=100)
    auto_publish: bool = True

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.reveal_end <= self.bidding_end:
            raise ValueError("reveal_end must be after bidding_end")
        total = sum(m.amount_lovelace for m in self.milestones)
        if total != self.budget_lovelace:
            raise ValueError("milestone amounts must add up to budget_lovelace")
        return self


class TenderPatch(BaseModel):
    """Draft edits. Send `milestones` to replace the plan (needed if the budget changes)."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: str | None = Field(default=None, max_length=20000)
    qualification_requirements: str | None = Field(default=None, max_length=12000)
    category: Category | None = None
    budget_lovelace: int | None = Field(default=None, gt=0, le=MAX_LOVELACE)
    bidding_end: UtcDatetime | None = None
    reveal_end: UtcDatetime | None = None
    buyer_key_hash: Hex56 | None = None
    auditor_key_hash: Hex56 | None = None
    milestones: list[MilestoneIn] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def _no_null_required(self) -> Self:
        for name in (
            "title",
            "description",
            "qualification_requirements",
            "category",
            "budget_lovelace",
            "bidding_end",
            "reveal_end",
        ):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    escrow_version: Annotated[int, Field(ge=1, le=2)] = 1
    escrow_tx: str | None = None
    midnight_contract: str | None = None


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    position: int
    amount_lovelace: int
    status: str
    review_note: str | None = None
    review_requested_at: datetime | None = None
    auditor_approved_at: datetime | None
    approved_at: datetime | None
    release_tx: str | None
    released_at: datetime | None


class TenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    qualification_requirements: str = ""
    integrity_policy: bool = False
    outcome: dict | None = None
    category: str
    budget_lovelace: int
    bidding_end: datetime
    reveal_end: datetime
    status: str
    buyer_key_hash: str | None
    auditor_key_hash: str | None
    escrow_version: int
    escrow_tx: str | None
    midnight_contract: str | None
    winner_payout_key: str | None
    winning_bid: int | None
    awarded_tx: str | None
    creator_id: int | None = None
    assigned_auditor_id: int | None = None
    created_at: datetime
    updated_at: datetime


class TenderDetail(TenderOut):
    milestones: list[MilestoneOut]

    @property
    def _minimum_bid(self) -> int:
        from app.services.settlement import minimum_bid
        try:
            return minimum_bid([m.amount_lovelace for m in self.milestones])
        except ValueError:
            return 1

    @computed_field
    @property
    def minimum_bid_lovelace(self) -> int:
        return self._minimum_bid if self.status == "draft" or self.escrow_version == 2 else 1
