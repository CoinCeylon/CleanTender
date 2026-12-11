"""Run an external command safely: argument list, no shell, timeout, captured output."""

import codecs
import logging
import time
from pathlib import Path
import shlex
import subprocess
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class CommandTimeout(Exception):
    pass


class CommandFailedToStart(Exception):
    pass


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


def build_argv(
    template: str, values: dict[str, str], optional: frozenset[str] = frozenset()
) -> list[str]:
    """Split a command template (shlex, no shell) and fill {placeholders}.

    Values are substituted AFTER splitting, so a value can never add arguments. When a
    placeholder is not used in the template, its value is appended in the order given,
    except keys listed in `optional`, which are only filled where the template asks for them.
    """
    if not template.strip():
        raise CommandFailedToStart("command is not configured")
    try:
        parts = shlex.split(template)
    except ValueError as exc:
        raise CommandFailedToStart("Invalid quoting in command template") from exc
    used: set[str] = set()
    argv: list[str] = []
    for part in parts:
        for key, value in values.items():
            token = "{" + key + "}"
            if token in part:
                part = part.replace(token, value)
                used.add(key)
        argv.append(part)
    argv.extend(v for k, v in values.items() if k not in used and k not in optional)
    return argv


def decode_output(data: bytes | None) -> str:
    """WSL service errors can be UTF-16LE even when Linux stdout is UTF-8.

    Decode streams separately. Do not remove arbitrary NULs from machine-readable
    protocol output: only diagnostics are sanitized before persistence.
    """
    if not data:
        return ""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    if data.startswith(codecs.BOM_UTF8):
        return data.decode("utf-8-sig", errors="replace")
    # BOM-less UTF-16 ASCII-heavy diagnostics have NULs in one byte lane.
    if len(data) >= 4:
        even, odd = data[::2], data[1::2]
        e, o = even.count(0) / len(even), odd.count(0) / len(odd)
        if o >= 0.5 and e <= 0.1:
            return data.decode("utf-16-le", errors="replace")
        if e >= 0.5 and o <= 0.1:
            return data.decode("utf-16-be", errors="replace")
    return data.decode("utf-8", errors="replace")


def safe_diagnostic(message: str) -> str:
    """PostgreSQL TEXT and JSONB reject NULs; avoid invalid Unicode surrogates too."""
    return message.replace("\x00", "").encode("utf-8", errors="replace").decode("utf-8")


def read_diagnostic_log(path: str) -> str:
    """Decode redirected command logs, including Windows/WSL failure output."""
    return decode_output(Path(path).read_bytes())


def run_command(argv: list[str], timeout: float, cwd: str | None = None) -> CommandResult:
    from app.core.config import settings
    if settings.profile == "test":
        raise CommandFailedToStart("External chain commands are disabled in the test profile")
    logger.info("running command %s", argv[0] if argv else "?")  # executable only, never args
    started = time.monotonic()
    try:
        proc = subprocess.run(  # noqa: S603  (argument list, shell=False)
            argv,
            capture_output=True,
            timeout=timeout,
            check=False,
            shell=False,
            cwd=cwd or None,
        )
    except subprocess.TimeoutExpired as exc:
        raise CommandTimeout(f"command timed out after {timeout}s") from exc
    except OSError as exc:
        raise CommandFailedToStart(f"could not start command: {type(exc).__name__}") from exc
    finally:
        logger.info("command %s finished after %.1fs", argv[0] if argv else "?", time.monotonic() - started)
    return CommandResult(proc.returncode, decode_output(proc.stdout), decode_output(proc.stderr))
