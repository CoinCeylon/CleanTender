"""Read a tender's sealed-bid contract from Midnight by running the reader script.

We do not decode the Midnight ledger here. The reader (midnight-hello/scripts/read-winner.ts) writes:
  {contractAddress, revealEnd, checkedAt, revealClosed, hasWinner, lowestBid, winnerPayout,
   bids: [{bidderKey, commitment, revealedAmount, placedAt, revealedAt}]}
Exit codes: 0 ok, 2 reveal window still open, 3 no bids were revealed.
The JSON is written in every one of those cases, so read_state() can show bids at any time.

RELAYER_READ_COMMAND example (run from the midnight-hello folder via RELAYER_READ_WORKDIR):
  npx tsx scripts/read-winner.ts {contract} {out}
"""

import json
import logging
import os
import re
import tempfile
from datetime import UTC, datetime
from threading import Lock
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import settings
from app.core.process import CommandFailedToStart, CommandTimeout, build_argv, run_command, safe_diagnostic

logger = logging.getLogger(__name__)

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


class MidnightReadError(Exception):
    """The read failed (retryable)."""


class RevealWindowOpen(Exception):
    """Reader exit code 2: not an error, try again later."""


class NoWinnerRevealed(Exception):
    """Reader exit code 3: no bids were revealed."""


class MidnightBid(BaseModel):
    """One public bid row from the ledger. Nothing secret."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    bidder_key: str = Field(alias="bidderKey", pattern=r"^[0-9a-fA-F]{64}$")
    commitment: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    revealed_amount: str | None = Field(default=None, alias="revealedAmount")


class WinnerInfo(BaseModel):
    """Exactly the reader's JSON. Values are kept as the reader wrote them (strings)."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    contract_address: str = Field(alias="contractAddress")
    tender_id: str | None = Field(default=None, alias="tenderId")
    max_budget: str | None = Field(default=None, alias="maxBudget")
    min_bid: str | None = Field(default=None, alias="minBid")
    reveal_end: str | None = Field(default=None, alias="revealEnd")
    checked_at: str | None = Field(default=None, alias="checkedAt")
    reveal_closed: bool = Field(alias="revealClosed")
    has_winner: bool = Field(alias="hasWinner")
    lowest_bid: str | None = Field(default=None, alias="lowestBid")
    winner_key: str | None = Field(default=None, alias="winnerKey", pattern=r"^[0-9a-fA-F]{64}$")
    winner_payout: str | None = Field(default=None, alias="winnerPayout")
    bids: list[MidnightBid] = Field(default_factory=list)

    def to_reader_json(self) -> str:
        """The winner file handed to relay.mjs (bids are not needed there)."""
        return json.dumps(self.model_dump(by_alias=True, exclude={"bids"}), sort_keys=True)


def _extract_json(text: str) -> dict[str, object] | None:
    text = text.strip()
    candidates = [text]
    candidates += [ln.strip() for ln in reversed(text.splitlines()) if ln.strip().startswith("{")]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def _workdir() -> str | None:
    return settings.relayer_read_workdir or settings.relayer_workdir or None


def stdout_reader_configured() -> bool:
    """The supplied WSL reader uses stdout, not a shared legacy output file."""
    template = settings.relayer_read_command
    return bool(re.search(r"\bbash\s+-[il]*c\b", template)) and "{out}" not in template


def _invoke(contract_address: str) -> tuple[int, dict[str, object] | None, str]:
    """Run the reader once. Returns (exit code, parsed JSON or None, stderr tail)."""
    if not _HEX64.match(contract_address):
        raise MidnightReadError("contract address is not 64 hex characters")
    template = settings.relayer_read_command
    shell_wrapper = bool(re.search(r"\bbash\s+-[il]*c\b", template))
    if shell_wrapper and "{contract}" not in template:
        # `bash -c "cmd" extra` hands extra args to bash as $0/$1, never to the script.
        raise MidnightReadError(
            "RELAYER_READ_COMMAND uses bash -c, so put {contract} inside the quoted command, e.g. "
            '\'wsl -d Ubuntu -- bash -lc "cd ~/midnight && npx tsx scripts/read-winner.ts {contract}"\''
        )
    workdir = _workdir()
    legacy_file = (
        Path(workdir or ".") / settings.relayer_read_output_file
        if settings.relayer_read_output_file and not shell_wrapper
        else None
    )
    with tempfile.TemporaryDirectory(prefix="ct-read-") as tmp:
        out_path = os.path.join(tmp, "winner.json")
        try:
            # {out} is appended when the template does not use it; read-winner.ts takes it as argv[3].
            argv = build_argv(
                settings.relayer_read_command, {"contract": contract_address, "out": out_path},
                optional=frozenset({"out"}) if shell_wrapper else frozenset(),
            )
        except CommandFailedToStart as exc:
            raise MidnightReadError(str(exc)) from exc
        # A stale file from an earlier run must never be mistaken for a fresh answer.
        if legacy_file is not None and legacy_file.exists():
            try:
                legacy_file.unlink()
            except OSError as exc:
                raise MidnightReadError("Could not clear the previous reader output file") from exc
        try:
            result = run_command(argv, settings.relayer_command_timeout_seconds, workdir)
        except (CommandTimeout, CommandFailedToStart) as exc:
            raise MidnightReadError(str(exc)) from exc

        tail = safe_diagnostic(result.stderr or result.stdout).strip()
        # Keep the start of the diagnostic (connection target/error) as well as the tail.
        if len(tail) > 440:
            tail = tail[:210] + " … " + tail[-210:]
        if result.returncode not in (0, 2, 3):
            return result.returncode, None, tail or "no diagnostic output"
        data: dict[str, object] | None = None
        try:
            if os.path.exists(out_path):
                data = _extract_json(Path(out_path).read_text(encoding="utf-8-sig"))
            if data is None:
                data = _extract_json(result.stdout)
            if data is None and legacy_file is not None and legacy_file.exists():
                data = _extract_json(legacy_file.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError) as exc:
            raise MidnightReadError("Could not read the reader output file") from exc
    return result.returncode, data, tail


def _parse(data: dict[str, object] | None, contract_address: str) -> WinnerInfo:
    if data is None:
        raise MidnightReadError("reader printed no JSON")
    try:
        info = WinnerInfo.model_validate(data)
    except ValidationError as exc:
        raise MidnightReadError("reader JSON does not match the contract") from exc
    if info.contract_address.lower() != contract_address.lower():
        raise MidnightReadError("reader answered for a different contract")
    return info


_observation_lock = Lock()
_last_read: dict[str, str] = {}


def last_read_observation() -> dict[str, str]:
    """Process-local, non-sensitive evidence for the worker heartbeat."""
    with _observation_lock:
        return dict(_last_read)


def _observe_read(status: str) -> None:
    with _observation_lock:
        _last_read.update(status=status, at=datetime.now(UTC).isoformat())


def read_state(contract_address: str) -> WinnerInfo:
    """Current public state, whether or not the reveal window has closed. Used to sync bids."""
    try:
        code, data, tail = _invoke(contract_address)
        if code not in (0, 2, 3):
            raise MidnightReadError(f"reader exited with code {code}: {tail}")
        info = _parse(data, contract_address)
    except MidnightReadError:
        _observe_read("failed")
        raise
    _observe_read("read succeeded")
    return info


def read_winner(contract_address: str) -> WinnerInfo:
    """Final result. Raises the exceptions above instead of guessing."""
    code, data, tail = _invoke(contract_address)
    if code not in (0, 2, 3):
        raise MidnightReadError(f"reader exited with code {code}: {tail}")
    info = _parse(data, contract_address)
    if not info.reveal_closed:
        raise RevealWindowOpen()
    if not info.has_winner:
        raise NoWinnerRevealed()
    if code != 0:
        raise MidnightReadError("Reader exit code disagrees with its result")
    logger.info("midnight read: revealClosed=%s hasWinner=%s", info.reveal_closed, info.has_winner)
    return info
