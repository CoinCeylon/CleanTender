"""Sealed-bid commitments: how a bid is sealed in the browser and checked at reveal.

Every vendor creates a random 32-byte SECRET in the browser and never sends it until the reveal.
From it the browser derives two public values (the same idea as the Midnight contract's
`derive(purpose, secretKey)`):

    bidder_key = sha256("cleantender:key:" + secret)
    commitment = sha256("cleantender:bid:" + secret + ":" + amount_lovelace)

Because the secret is private and random, nobody can work out the amount from the commitment.
At reveal the vendor sends the secret and the amount; we recompute both values and compare.

LEGACY bids (placed with the old BidForm) used the public bidder_key itself as the secret and
hashed the ADA amount exactly as typed:

    commitment = sha256("cleantender:bid:" + bidder_key + ":" + ada_text)

They can still be revealed with the bidder key as the secret and the ADA text as typed.
"""

import hashlib
import hmac
from decimal import Decimal, InvalidOperation

KEY_PREFIX = "cleantender:key:"
BID_PREFIX = "cleantender:bid:"


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def bidder_key_for(secret: str) -> str:
    return _sha256_hex(KEY_PREFIX + secret.lower())


def commitment_for(secret: str, amount_lovelace: int) -> str:
    return _sha256_hex(f"{BID_PREFIX}{secret.lower()}:{amount_lovelace}")


def legacy_commitment_for(bidder_key: str, ada_text: str) -> str:
    return _sha256_hex(f"{BID_PREFIX}{bidder_key}:{ada_text}")


def ada_text_to_lovelace(ada_text: str) -> int | None:
    """Same result as the browser's Math.round(parseFloat(text) * 1_000_000) for normal input."""
    try:
        value = Decimal(ada_text.strip())
    except (InvalidOperation, ValueError):
        return None
    if not value.is_finite() or value <= 0:
        return None
    return int((value * 1_000_000).to_integral_value(rounding="ROUND_HALF_UP"))


def _eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.lower(), b.lower())


def verify_reveal(
    *,
    stored_bidder_key: str,
    stored_commitment: str,
    secret: str,
    amount_lovelace: int,
    amount_text: str | None,
) -> str | None:
    """Return 'v2' or 'legacy' when the reveal matches the sealed bid, otherwise None."""
    secret = secret.strip().lower()
    if _eq(bidder_key_for(secret), stored_bidder_key):
        if _eq(commitment_for(secret, amount_lovelace), stored_commitment):
            return "v2"
        return None
    # Old BidForm: the public key was the secret and the ADA text was hashed as typed.
    if amount_text is not None and _eq(secret, stored_bidder_key):
        text = amount_text.strip()
        if _eq(legacy_commitment_for(stored_bidder_key, text), stored_commitment):
            return "legacy"
    return None


# ---- Midnight mode (contract v2): the browser seals, Midnight checks -----------------------------
# Byte-for-byte what tender.compact computes with persistentHash (verified against
# @midnight-ntwrk/compact-runtime):
#   bidder     = SHA-256(secret)
#   commitment = SHA-256(le8(tender_id) || secret || le8(amount) || payout)

def _le8(n: int) -> bytes:
    return int(n).to_bytes(8, "little")


def midnight_bidder_key(secret_hex: str) -> str:
    return hashlib.sha256(bytes.fromhex(secret_hex)).hexdigest()


def midnight_commitment(tender_id: int, secret_hex: str, amount_lovelace: int, payout_hex: str) -> str:
    data = _le8(tender_id) + bytes.fromhex(secret_hex) + _le8(amount_lovelace) + bytes.fromhex(payout_hex)
    return hashlib.sha256(data).hexdigest()
