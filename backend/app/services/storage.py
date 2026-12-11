"""Save and hash uploaded files. The client's filename is never used as a path."""

import hashlib
import os
import re
import uuid
import zipfile
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.config import settings
from app.core.errors import AppError

CHUNK = 1024 * 1024

# extension -> (content type, magic prefix)
ALLOWED: dict[str, tuple[str, bytes]] = {
    "pdf": ("application/pdf", b"%PDF-"),
    "png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    "jpg": ("image/jpeg", b"\xff\xd8\xff"),
    "jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        b"PK\x03\x04",
    ),
}


def validate_docx(stream: BinaryIO) -> None:
    """Bounded OOXML container inspection, not a malware scanner."""
    try:
        with zipfile.ZipFile(stream) as z:
            rows=z.infolist()
            names={r.filename for r in rows}
            if len(rows)>500 or len(names)!=len(rows) or not {'[Content_Types].xml','word/document.xml','_rels/.rels'} <= names:
                raise ValueError('not a bounded Word document')
            if sum(r.file_size for r in rows)>64*1024*1024:
                raise ValueError('expanded size exceeds limit')
            for r in rows:
                name=r.filename
                low=name.lower()
                if (name.startswith('/') or '\\' in name or ':' in name or '..' in name.split('/')
                    or r.flag_bits & 1 or stat.S_ISLNK(r.external_attr >> 16)
                    or r.file_size>32*1024*1024 or (r.file_size>1024*1024 and r.file_size>200*max(1,r.compress_size))
                    or 'vbaproject' in low or low.startswith(('word/embeddings/','word/activex/'))):
                    raise ValueError('unsafe document container')
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError) as exc:
        raise AppError(415,'unsupported_media_type','DOCX must be a bounded, non-encrypted Word document without embedded objects or macros.') from exc


@dataclass(frozen=True)
class StoredFile:
    display_name: str
    content_type: str
    size_bytes: int
    sha256: str
    storage_path: str  # relative to STORAGE_DIR: "<uuid>.<ext>"


def storage_root() -> Path:
    root = Path(settings.storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def clean_filename(name: str | None) -> str:
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    return base[:255] or "file"


def save_upload(stream: BinaryIO, client_filename: str | None) -> StoredFile:
    display = clean_filename(client_filename)
    ext = display.rsplit(".", 1)[-1].lower() if "." in display else ""
    if ext not in ALLOWED:
        raise AppError(415, "unsupported_media_type", "Only pdf, png, jpg and docx are allowed")
    content_type, magic = ALLOWED[ext]
    max_bytes = settings.max_upload_mb * 1024 * 1024

    root = storage_root()
    stored_name = f"{uuid.uuid4().hex}.{'jpg' if ext == 'jpeg' else ext}"
    final = root / stored_name
    temp = root / f".{stored_name}.part"
    digest = hashlib.sha256()
    size = 0
    first = True
    try:
        with open(temp, "wb") as out:
            while chunk := stream.read(CHUNK):
                if first:
                    if not chunk.startswith(magic):
                        raise AppError(
                            415, "unsupported_media_type", "File content does not match its type"
                        )
                    first = False
                size += len(chunk)
                if size > max_bytes:
                    raise AppError(
                        413, "payload_too_large", f"File is larger than {settings.max_upload_mb} MB"
                    )
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise AppError(422, "validation_error", "File is empty")
        if ext == "docx":
            with temp.open("rb") as source:
                validate_docx(source)
        os.replace(temp, final)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return StoredFile(display, content_type, size, digest.hexdigest(), stored_name)


def resolve_path(storage_path: str) -> Path:
    """Map a stored name to a file inside STORAGE_DIR; refuse anything that escapes it."""
    root = storage_root()
    path = (root / storage_path).resolve()
    if path.parent != root:
        raise AppError(404, "not_found", "File not found")
    return path
