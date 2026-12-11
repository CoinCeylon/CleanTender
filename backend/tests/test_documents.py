import hashlib
import os
import re
from pathlib import Path

from tests.conftest import STORAGE
from tests.helpers import tender_payload

PDF = b"%PDF-1.4\n" + os.urandom(5000)


def new_tender(client) -> int:
    return client.post("/tenders", json=tender_payload()).json()["id"]


def test_upload_hash_and_identical_download(client, db):
    tid = new_tender(client)
    r = client.post(
        f"/tenders/{tid}/documents",
        files={"file": ("../../etc/evil name.pdf", PDF, "application/octet-stream")},
    )
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert doc["size_bytes"] == len(PDF)
    assert doc["filename"] == "evil name.pdf"  # path parts dropped
    assert doc["content_type"] == "application/pdf"

    # the client's filename is not used for storage: a UUID name is
    from app.models.document import Document

    stored = db.get(Document, doc["id"]).storage_path
    assert re.fullmatch(r"[0-9a-f]{32}\.pdf", stored)
    assert (Path(STORAGE) / stored).read_bytes() == PDF

    download = client.get(f"/documents/{doc['id']}/download")
    assert download.status_code == 200
    assert download.content == PDF
    assert hashlib.sha256(download.content).hexdigest() == doc["sha256"]

    listed = client.get(f"/tenders/{tid}/documents").json()
    assert [d["sha256"] for d in listed] == [doc["sha256"]]


def test_rejects_disallowed_extension_and_wrong_content(client):
    tid = new_tender(client)
    r = client.post(f"/tenders/{tid}/documents", files={"file": ("run.exe", b"MZ", "text/plain")})
    assert r.status_code == 415
    r = client.post(f"/tenders/{tid}/documents", files={"file": ("fake.pdf", b"not a pdf", "x/y")})
    assert r.status_code == 415
    assert list(Path(STORAGE).iterdir()) == []


def test_size_limit_leaves_no_file(client):
    tid = new_tender(client)
    big = b"%PDF-" + b"0" * (1024 * 1024 + 10)  # MAX_UPLOAD_MB=1 in tests
    r = client.post(
        f"/tenders/{tid}/documents", files={"file": ("big.pdf", big, "application/pdf")}
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "payload_too_large"
    assert list(Path(STORAGE).iterdir()) == []


def test_empty_file_and_missing_tender(client):
    tid = new_tender(client)
    assert client.post(
        f"/tenders/{tid}/documents", files={"file": ("a.pdf", b"", "application/pdf")}
    ).status_code in (415, 422)
    r = client.post("/tenders/999/documents", files={"file": ("a.pdf", PDF, "application/pdf")})
    assert r.status_code == 404
    assert list(Path(STORAGE).iterdir()) == []


def test_download_unknown_document_404(client):
    assert client.get("/documents/12345/download").status_code == 404


def test_storage_never_serves_outside_root():
    import pytest

    from app.core.errors import AppError
    from app.services import storage

    with pytest.raises(AppError):
        storage.resolve_path("../outside.pdf")
