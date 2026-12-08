"""Upload, list, download and delete research papers."""

import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import accessible_profile_ids, ensure_profile_access, get_current_user, require_admin
from app.models import Document, Profile, User
from app.rag.pipeline import guess_metadata, ingest_file
from app.rag.vectorstore import get_vectorstore
from app.schemas import DocumentOut

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_EXT = {".pdf", ".txt", ".md"}


def _get_accessible_doc(doc_id: int, user: User, db: Session) -> Document:
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    ensure_profile_access(user, doc.profile_id, db)
    return doc


@router.get("", response_model=list[DocumentOut])
def list_documents(
    profile_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    allowed = accessible_profile_ids(user, db)
    if profile_id is not None:
        ensure_profile_access(user, profile_id, db)
        allowed = [profile_id]
    return db.query(Document).filter(Document.profile_id.in_(allowed)).order_by(Document.created_at.desc()).all()


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    profile_id: int = Form(...),
    file: UploadFile = File(...),
    title: str = Form(""),
    authors: str = Form(""),
    year: int | None = Form(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = get_settings()
    if not user.is_admin and not s.users_can_upload:
        raise HTTPException(403, "Only administrators can upload papers")
    ensure_profile_access(user, profile_id, db)

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(415, f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    data = await file.read()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {s.max_upload_mb} MB")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(415, "File does not look like a valid PDF")

    stored = s.upload_dir / f"{uuid.uuid4().hex}{ext}"
    stored.write_bytes(data)

    try:
        g_title, g_authors = guess_metadata(stored)
    except Exception as e:  # unreadable/encrypted PDF
        stored.unlink(missing_ok=True)
        raise HTTPException(422, f"Could not read file: {e}") from e

    doc = Document(
        title=(title or g_title)[:300],
        authors=(authors or g_authors)[:500],
        year=year,
        filename=file.filename or stored.name,
        stored_path=str(stored),
        profile_id=profile_id,
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        doc.num_pages, doc.num_chunks = ingest_file(stored, doc.id, profile_id, doc.title)
    except Exception as e:
        log.exception("Ingestion failed")
        get_vectorstore().delete_document(doc.id)
        db.delete(doc)
        db.commit()
        stored.unlink(missing_ok=True)
        raise HTTPException(422, f"Indexing failed: {e}") from e

    if doc.num_chunks == 0:
        db.delete(doc)
        db.commit()
        stored.unlink(missing_ok=True)
        raise HTTPException(422, "No extractable text found (is this a scanned PDF? Run OCR first).")

    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _get_accessible_doc(doc_id, user, db)


@router.get("/{doc_id}/file")
def download_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_accessible_doc(doc_id, user, db)
    return FileResponse(doc.stored_path, filename=doc.filename)


@router.patch("/{doc_id}/move", response_model=DocumentOut, dependencies=[Depends(require_admin)])
def move_document(doc_id: int, profile_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    if not db.get(Profile, profile_id):
        raise HTTPException(404, "Profile not found")
    get_vectorstore().move_document(doc_id, profile_id)
    doc.profile_id = profile_id
    db.commit()
    db.refresh(doc)
    return doc


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_accessible_doc(doc_id, user, db)
    if not user.is_admin and doc.uploaded_by != user.id:
        raise HTTPException(403, "Only the uploader or an admin can delete this paper")
    get_vectorstore().delete_document(doc.id)
    Path(doc.stored_path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
