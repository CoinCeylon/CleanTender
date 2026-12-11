from datetime import UTC, datetime, timedelta
from typing import Any


def tender_payload(**overrides: Any) -> dict[str, Any]:
    now = datetime.now(UTC)
    body: dict[str, Any] = {
        "title": "Road repair",
        "description": "Resurface the high street",
        "category": "works",
        "budget_lovelace": 10_000_000,
        "bidding_end": (now + timedelta(days=1)).isoformat(),
        "reveal_end": (now + timedelta(days=2)).isoformat(),
        "milestones": [{"amount_lovelace": 4_000_000}, {"amount_lovelace": 6_000_000}],
    }
    body.update(overrides)
    return body


PUBLISH_BODY = {"escrow_tx": "aa" * 32, "midnight_contract": "bb" * 32}
