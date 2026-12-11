from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

_lower = AfterValidator(lambda v: v.lower())

# Cardano key hash (28 bytes), transaction hash / Midnight address (32 bytes).
Hex56 = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{56}$"), _lower]
Hex64 = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{64}$"), _lower]

MAX_LOVELACE = 9_007_199_254_740_991  # maximum exact JSON integer in the browser
Lovelace = Annotated[int, "lovelace"]


def to_utc(value: datetime) -> datetime:
    """Naive datetimes are taken as UTC; aware ones are converted to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(to_utc)]
