"""Read-only access to Cardano through Blockfrost. The backend never signs or sends anything.

It follows the escrow's chain of transactions to learn how many milestones have been paid:
  lock -> SetWinner -> Release 1 -> Release 2 -> ...
Each spent escrow output carries a datum whose last field is the number of milestones paid so far.
"""
import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.core.config import settings

log = logging.getLogger("cardano")

MAX_HOPS = 100


class CardanoError(Exception):
    """Blockfrost could not be reached or answered something unexpected."""


# ----------------------------------------------------------------------------- Blockfrost

# One process-local circuit for authentication failures on read-only requests.
# No retry suppression for writes: transaction submission is handled separately.
_auth_block_until = 0.0
_auth_block_config = None
PREPROD_URL = "https://cardano-preprod.blockfrost.io/api/v0"


def probe_auth() -> dict[str, str]:
    """Authenticated read, no funds or wallet access; do not return raw errors/keys."""
    if settings.profile == "test":
        return {"status": "not configured", "detail": "External checks disabled in test profile."}
    key = settings.blockfrost_project_id
    base = settings.blockfrost_base_url.rstrip("/")
    if base != PREPROD_URL or not key.startswith("preprod"):
        return {"status": "configuration error", "detail": "Configure a Cardano Preprod project ID and endpoint."}
    req = urllib.request.Request(base + "/blocks/latest", headers={"project_id": key})
    try:
        with urllib.request.urlopen(req, timeout=6) as response:
            data = json.load(response)
        if not isinstance(data, dict) or not data.get("hash"):
            return {"status": "unexpected response", "detail": "Blockfrost did not return a latest block."}
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"status": "authentication failed", "detail": "Blockfrost rejected the project ID. Check credentials and network selection."}
        if exc.code in (402, 429):
            return {"status": "quota or rate limit", "detail": "Check Blockfrost quota and rate limits."}
        return {"status": "unavailable", "detail": f"Blockfrost HTTP {exc.code}."}
    except (OSError, ValueError):
        return {"status": "unavailable", "detail": "Blockfrost read failed. Check connectivity and provider status."}
    return {"status": "authenticated", "detail": "Latest Preprod block retrieved. Wallet funding and transaction finality remain unverified."}


def _get(path: str) -> dict | None:
    """GET from Blockfrost. Returns None when the transaction is not there (yet)."""
    global _auth_block_until, _auth_block_config
    config = (settings.blockfrost_base_url, settings.blockfrost_project_id)
    if _auth_block_config == config and time.monotonic() < _auth_block_until:
        raise CardanoError("Blockfrost authentication rejected; read requests paused briefly. Check project ID.")
    if not settings.blockfrost_project_id:
        raise CardanoError("BLOCKFROST_PROJECT_ID is not set in .env")
    request = urllib.request.Request(
        settings.blockfrost_base_url.rstrip("/") + path,
        headers={"project_id": settings.blockfrost_project_id},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            _auth_block_config = config
            _auth_block_until = time.monotonic() + 120
        if exc.code == 404:
            return None
        raise CardanoError(f"Blockfrost answered {exc.code} for {path}")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise CardanoError(f"Could not reach Blockfrost: {exc}")


def original_escrow_unspent(escrow_tx: str) -> bool:
    """Read-only recovery guard. Unknown/absent indexer evidence must not permit a retry."""
    import re
    if not re.fullmatch(r"[0-9a-fA-F]{64}", escrow_tx):
        raise CardanoError("Invalid escrow reference")
    data = _get(f"/txs/{escrow_tx}/utxos")
    if not isinstance(data, dict):
        raise CardanoError("Original escrow transaction is not indexed")
    outputs = [o for o in data.get("outputs", []) if o.get("inline_datum")]
    if len(outputs) != 1 or "consumed_by_tx" not in outputs[0]:
        raise CardanoError("Original escrow consumption state is unknown")
    return outputs[0]["consumed_by_tx"] is None


# ----------------------------------------------------------------------------- CBOR / datum

_BREAK = object()


@dataclass
class Constr:
    index: int
    fields: list


def _decode(data: bytes, pos: int):
    """Minimal CBOR reader, enough for Plutus data. Returns (value, next position)."""
    initial = data[pos]
    pos += 1
    major, info = initial >> 5, initial & 0x1F

    if major == 7 and info == 31:
        return _BREAK, pos

    indefinite = info == 31
    length = 0
    if not indefinite:
        if info < 24:
            length = info
        else:
            size = {24: 1, 25: 2, 26: 4, 27: 8}.get(info)
            if size is None:
                raise ValueError("unsupported CBOR length")
            if pos + size > len(data):
                raise ValueError("truncated CBOR length")
            length = int.from_bytes(data[pos:pos + size], "big")
            pos += size

    if major == 0:
        return length, pos
    if major == 1:
        return -1 - length, pos
    if major == 2:  # byte string
        if indefinite:
            chunks = b""
            while True:
                chunk, pos = _decode(data, pos)
                if chunk is _BREAK:
                    return chunks, pos
                chunks += chunk
        if pos + length > len(data):
            raise ValueError("truncated CBOR bytes")
        return data[pos:pos + length], pos + length
    if major == 4:  # array
        items = []
        if indefinite:
            while True:
                item, pos = _decode(data, pos)
                if item is _BREAK:
                    return items, pos
                items.append(item)
        for _ in range(length):
            item, pos = _decode(data, pos)
            items.append(item)
        return items, pos
    if major == 6:  # tag
        inner, pos = _decode(data, pos)
        if length in (2, 3) and isinstance(inner, bytes):  # big integers
            number = int.from_bytes(inner, "big")
            return (number if length == 2 else -1 - number), pos
        if 121 <= length <= 127:
            return Constr(length - 121, inner), pos
        if 1280 <= length <= 1400:
            return Constr(length - 1280 + 7, inner), pos
        if length == 102 and isinstance(inner, list) and len(inner) == 2:
            return Constr(inner[0], inner[1]), pos
        raise ValueError(f"unsupported CBOR tag {length}")
    raise ValueError(f"unsupported CBOR type {major}")


@dataclass
class EscrowDatum:
    vendor_set: bool
    milestones: list[int]
    paid: int


def decode_datum(cbor_hex: str) -> EscrowDatum:
    """Reads the escrow datum: buyer, auditor, vendor (option), milestones, paid."""
    try:
        data = bytes.fromhex(cbor_hex)
        value, end = _decode(data, 0)
    except (IndexError, TypeError, ValueError, RecursionError) as exc:
        raise CardanoError("The escrow datum contains invalid CBOR.") from exc
    if (
        end != len(data)
        or not isinstance(value, Constr)
        or value.index != 0
        or not isinstance(value.fields, list)
        or len(value.fields) != 5
    ):
        raise CardanoError("The escrow datum does not have the expected shape.")
    _buyer, _auditor, vendor, milestones, paid = value.fields
    if not isinstance(vendor, Constr) or not isinstance(milestones, list) or not isinstance(paid, int):
        raise CardanoError("The escrow datum fields have unexpected types.")
    return EscrowDatum(vendor_set=vendor.index == 0, milestones=milestones, paid=paid)


# ----------------------------------------------------------------------------- escrow history

@dataclass
class EscrowState:
    releases: list[tuple[int, str]]  # (milestone position, transaction that paid it)
    paid: int
    finished: bool  # the escrow was emptied by its last release


def escrow_state(escrow_tx: str, awarded_tx: str) -> EscrowState | None:
    """Returns the milestone payments seen on the chain, or None if a transaction is not indexed yet."""
    lock = _get(f"/txs/{escrow_tx}/utxos")
    if lock is None:
        return None
    escrow_outputs = [o for o in lock.get("outputs", []) if o.get("inline_datum")]
    if len(escrow_outputs) != 1:
        raise CardanoError("The lock transaction must have exactly one output with an inline datum.")
    address = escrow_outputs[0]["address"]

    # Validate the award actually spends the original locked output and names a winner.
    award = _get(f"/txs/{awarded_tx}/utxos")
    if award is None:
        return None
    lock_output = escrow_outputs[0]
    def spends(data, previous, index):
        return any(i.get("tx_hash") == previous and i.get("output_index") == index for i in data.get("inputs", []))
    if not spends(award, escrow_tx, lock_output["output_index"]):
        raise CardanoError("Award does not spend the original escrow output")
    releases: list[tuple[int, str]] = []
    tx, data = awarded_tx, award
    expected_plan = None
    for _ in range(MAX_HOPS):
        outputs = [o for o in data.get("outputs", []) if o.get("address") == address and o.get("inline_datum")]
        if not outputs:
            if expected_plan is None or len(releases) != len(expected_plan):
                raise CardanoError("Escrow disappeared before all milestones were released")
            return EscrowState(releases, paid=len(releases), finished=True)
        if len(outputs) != 1:
            raise CardanoError("Expected one continuing escrow output")
        output = outputs[0]
        if "consumed_by_tx" not in output:
            raise CardanoError("Blockfrost did not report consumed_by_tx for the escrow output.")
        datum = decode_datum(output["inline_datum"])
        if not datum.vendor_set or datum.paid != len(releases):
            raise CardanoError("Unexpected escrow milestone counter or vendor")
        if expected_plan is None:
            expected_plan = datum.milestones
        elif datum.milestones != expected_plan:
            raise CardanoError("Milestone plan changed after award")
        spent_by = output["consumed_by_tx"]
        if not spent_by:  # still unspent: this is the current escrow
            return EscrowState(releases, paid=datum.paid, finished=False)
        next_tx = _get(f"/txs/{spent_by}/utxos")
        if next_tx is None:
            return None
        if not spends(next_tx, tx, output["output_index"]):
            raise CardanoError("Reported transaction did not spend the expected escrow output")
        releases.append((datum.paid, spent_by))  # spending this output paid milestone number datum.paid
        tx, data = spent_by, next_tx
    raise CardanoError("The escrow history is longer than expected.")
