from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ConflictError
from app.core.security import ensure_can_view, get_principal, Principal, ensure_can_manage, require_buyer
from app.db.session import get_db
from app.models.document import Document
from app.schemas.document import DocumentOut
from app.services import storage, auto_open
from app.services import tender_lifecycle as lifecycle

router = APIRouter(tags=["documents"])
DbSession = Annotated[Session, Depends(get_db)]


@router.post("/tenders/{tender_id}/documents", response_model=DocumentOut, status_code=201)
def upload_document(
    tender_id: int,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    who: Annotated[Principal, Depends(require_buyer)],
) -> Document:
    tender = lifecycle.get_tender(db, tender_id, lock=True)  # 404 before any bytes are stored
    ensure_can_manage(who, tender.creator_id)
    if tender.status != "draft" or auto_open.state_of(db, tender).state != "idle":
        raise ConflictError("documents_frozen", "Tender documents can only be added to an editable draft before automatic opening.")
    stored = storage.save_upload(file.file, file.filename)
    doc = Document(
        tender_id=tender_id,
        filename=stored.display_name,
        content_type=stored.content_type,
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        storage_path=stored.storage_path,
    )
    try:
        db.add(doc)
        db.commit()
    except Exception:
        db.rollback()
        storage.resolve_path(stored.storage_path).unlink(missing_ok=True)
        raise
    db.refresh(doc)
    return doc


@router.get("/tenders/{tender_id}/documents", response_model=list[DocumentOut])
def list_documents(tender_id: int, db: DbSession, who: Annotated[Principal, Depends(get_principal)]) -> list[Document]:
    ensure_can_view(who, lifecycle.get_tender(db, tender_id))
    stmt = select(Document).where(Document.tender_id == tender_id).order_by(Document.id)
    return list(db.scalars(stmt).all())


@router.get("/documents/{document_id}/download")
def download_document(document_id: int, db: DbSession, who: Annotated[Principal, Depends(get_principal)]) -> FileResponse:
    doc = db.get(Document, document_id)
    if doc is None:
        raise NotFoundError("Document")
    ensure_can_view(who, lifecycle.get_tender(db, doc.tender_id))
    path = storage.resolve_path(doc.storage_path)  # built from our own stored name only
    if not path.is_file():
        raise NotFoundError("File")
    return FileResponse(path, media_type=doc.content_type, filename=doc.filename, headers={"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})


@router.delete("/documents/{document_id}")
def remove_draft_document(document_id: int, db: DbSession, who: Annotated[Principal, Depends(require_buyer)]) -> dict[str, str]:
    doc = db.get(Document, document_id)
    if doc is None:
        raise NotFoundError("Document")
    tender = lifecycle.get_tender(db, doc.tender_id, lock=True)
    ensure_can_manage(who, tender.creator_id)
    if tender.status != "draft" or auto_open.state_of(db,tender).state != "idle":
        raise ConflictError("documents_frozen", "Published or opening documents cannot be removed.")
    path = storage.resolve_path(doc.storage_path)
    db.delete(doc)
    db.commit()
    # An unlink failure may leave an orphan file but never restore a public reference.
    try: path.unlink(missing_ok=True)
    except OSError: pass
    return {"status":"removed"}
