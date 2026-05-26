import os
import uuid
import json
import fitz  # PyMuPDF

from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime

from app.auth.security import get_current_user
from app.db.models import Document, get_db, SessionLocal
from app.vectorstore.pgvector import add_chunks_to_vectorstore, delete_document_vectors
from app.db.supabase_client import get_supabase_admin

router = APIRouter(prefix="/documents", tags=["Documents"])

UPLOAD_DIR = "./uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
SUPABASE_BUCKET = "documents"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150


# ── Schemas ──────────────────────────────────────────────────────────────────

class DocumentResponse(BaseModel):
    id: int
    filename: str
    original_name: str
    file_type: str
    file_size: int
    page_count: int
    chunk_count: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


# ── Helpers ──────────────────────────────────────────────────────────────────

def extract_text_from_pdf(filepath: str) -> tuple[str, int]:
    doc = fitz.open(filepath)
    pages = doc.page_count
    text = "\n".join(page.get_text("text") for page in doc)
    doc.close()
    return text.strip(), pages


def extract_text_from_txt(filepath: str) -> tuple[str, int]:
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    pages = max(1, len(content) // 3000)
    return content.strip(), pages


def chunk_text(text: str, document_id: int, doc_name: str) -> list[dict]:
    chunks = []
    start = 0
    idx = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        chunks.append({
            "text": text[start:end],
            "metadata": {
                "document_id": document_id,
                "document_name": doc_name,
                "chunk_index": idx,
                "char_start": start,
                "char_end": end,
            }
        })
        start += CHUNK_SIZE - CHUNK_OVERLAP
        idx += 1
    return chunks


def upload_to_supabase_storage(filepath: str, storage_path: str):
    """Upload file to Supabase Storage bucket."""
    try:
        admin = get_supabase_admin()
        with open(filepath, "rb") as f:
            admin.storage.from_(SUPABASE_BUCKET).upload(
                path=storage_path,
                file=f.read(),
                file_options={"upsert": "true"}
            )
    except Exception:
        pass  # Storage upload is best-effort; local copy always kept


def process_document_bg(doc_id: int, filepath: str, file_type: str, auth_user_id: str):
    """
    Background task: extract text → chunk → embed into Supabase pgvector.
    Runs outside the request/response cycle.
    """
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return

        # Extract text
        if file_type == "pdf":
            text, pages = extract_text_from_pdf(filepath)
        else:
            text, pages = extract_text_from_txt(filepath)

        if not text:
            doc.status = "error"
            db.commit()
            return

        # Chunk
        chunks = chunk_text(text, doc_id, doc.original_name)

        # Embed & store in Supabase pgvector
        add_chunks_to_vectorstore(auth_user_id, doc_id, chunks)

        # Update metadata
        doc.page_count = pages
        doc.chunk_count = len(chunks)
        doc.status = "ready"
        db.commit()
    except Exception as e:
        print(f"[process_document_bg] Embedding failed for doc {doc_id}: {e}")
        import traceback
        traceback.print_exc()
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            doc.status = "error"
            db.commit()
    finally:
        db.close()


# ── Routes ───────────────────────────────────────────────────────────────────

@router.post("/upload", response_model=DocumentResponse, status_code=201,
             summary="Upload a PDF or text file for AI Q&A")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Upload a PDF or .txt file.
    - Text is extracted (PyMuPDF for PDF)
    - Chunked into overlapping segments
    - Embedded via OpenAI and stored in Supabase pgvector
    - Metadata stored in Supabase PostgreSQL

    Poll `GET /documents/{id}` to check `status` (processing → ready).
    """
    fname = file.filename.lower()
    if fname.endswith(".pdf"):
        file_type = "pdf"
    elif fname.endswith(".txt"):
        file_type = "txt"
    else:
        raise HTTPException(status_code=400, detail="Only PDF and TXT files are supported")

    content = await file.read()
    safe_name = f"{uuid.uuid4()}_{file.filename}"
    filepath = os.path.join(UPLOAD_DIR, safe_name)
    with open(filepath, "wb") as f:
        f.write(content)

    # Create DB record
    doc = Document(
        auth_user_id=current_user["id"],
        filename=safe_name,
        original_name=file.filename,
        file_type=file_type,
        file_size=len(content),
        status="processing"
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Also upload to Supabase Storage
    storage_path = f"{current_user['id']}/{safe_name}"
    background_tasks.add_task(upload_to_supabase_storage, filepath, storage_path)

    # Process in background
    background_tasks.add_task(
        process_document_bg, doc.id, filepath, file_type, current_user["id"]
    )

    return doc


@router.get("/", response_model=list[DocumentResponse], summary="List your uploaded documents")
def list_documents(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Returns all documents belonging to the current user."""
    return db.query(Document).filter(
        Document.auth_user_id == current_user["id"]
    ).order_by(Document.created_at.desc()).all()


@router.get("/{document_id}", response_model=DocumentResponse, summary="Get document status")
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.auth_user_id == current_user["id"]
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.delete("/{document_id}", status_code=204, summary="Delete a document")
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Removes document metadata, pgvector embeddings, and Supabase Storage file."""
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.auth_user_id == current_user["id"]
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Remove from pgvector
    delete_document_vectors(current_user["id"], document_id)

    # Remove from Supabase Storage
    try:
        admin = get_supabase_admin()
        admin.storage.from_(SUPABASE_BUCKET).remove([f"{current_user['id']}/{doc.filename}"])
    except Exception:
        pass

    # Remove local file
    filepath = os.path.join(UPLOAD_DIR, doc.filename)
    if os.path.exists(filepath):
        os.remove(filepath)

    db.delete(doc)
    db.commit()
