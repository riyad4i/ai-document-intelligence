
import io
import os
import shutil
import uuid

from pathlib import Path
from datetime import datetime, timezone
from typing import Any

import pymupdf
import pytesseract

# Configure Tesseract using an absolute executable path.
# This handles VS Code/Uvicorn environments where PATH may differ.
def configure_tesseract() -> str:
    configured_value = os.getenv("TESSERACT_CMD", "").strip()

    candidates = [
        configured_value,
        shutil.which("tesseract") or "",
        "/opt/homebrew/bin/tesseract",  # Apple Silicon Homebrew
        "/usr/local/bin/tesseract",     # Intel Mac Homebrew
        "/usr/bin/tesseract",
    ]

    for candidate in candidates:
        if not candidate:
            continue

        resolved = shutil.which(candidate)
        if resolved and Path(resolved).is_file():
            return str(Path(resolved).resolve())

        candidate_path = Path(candidate).expanduser()
        if candidate_path.is_file():
            return str(candidate_path.resolve())

    raise RuntimeError(
        "Tesseract executable not found. Install it and ensure it is "
        "available at /opt/homebrew/bin/tesseract or set TESSERACT_CMD "
        "to its full executable path."
    )


TESSERACT_CMD = configure_tesseract()
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
print(f"Tesseract executable configured: {TESSERACT_CMD}")

# Confirm that the executable can actually start.
try:
    pytesseract.get_tesseract_version()
except Exception as exc:
    raise RuntimeError(
        f"Tesseract was found at '{TESSERACT_CMD}' but could not run: {exc}"
    ) from exc

from PIL import Image, ImageSequence

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    HTTPException,
    BackgroundTasks,
    Query
)

from pydantic import BaseModel, Field

from sqlalchemy import or_, cast, Text

from backend.database import SessionLocal
from .models import Document, ProcessingHistory, DocumentEmbedding
from .semantic_search import generate_embedding, calculate_similarity


router = APIRouter(
    prefix="/documents",
    tags=["Documents"]
)


# Configuration
MAX_FILE_SIZE = 20 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff"
}

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def current_time():
    return datetime.now(timezone.utc)


# Database helpers

def get_document(document_id: str):
    db = SessionLocal()

    try:
        return db.query(Document).filter(
            Document.id == document_id
        ).first()

    finally:
        db.close()


def update_status(document_id, status, error=None):
    db = SessionLocal()

    try:
        document = db.query(Document).filter(
            Document.id == document_id
        ).first()

        if document:
            document.status = status
            document.error_message = error
            document.updated_at = current_time()

            db.commit()

    finally:
        db.close()


# Processing history helper

def log_processing_history(
    document_id: str,
    action: str,
    status: str,
    message: str = None,
    details: dict = None
):
    db = SessionLocal()

    try:
        history = ProcessingHistory(
            document_id=document_id,
            action=action,
            status=status,
            message=message,
            details=details
        )

        db.add(history)
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# OCR extraction

def extract_image_text(image):
    image = image.convert("RGB")

    return pytesseract.image_to_string(
        image,
        lang="eng"
    ).strip()


def extract_document_content(file_path, extension):

    pages = []

    if extension == ".pdf":

        pdf = pymupdf.open(file_path)

        try:

            if pdf.needs_pass:
                raise ValueError(
                    "Password-protected PDFs are not supported."
                )

            for number, page in enumerate(pdf, start=1):

                text = page.get_text("text").strip()
                method = "digital"

                if not text:

                    pix = page.get_pixmap(
                        matrix=pymupdf.Matrix(2, 2),
                        alpha=False
                    )

                    image = Image.frombytes(
                        "RGB",
                        [pix.width, pix.height],
                        pix.samples
                    )

                    text = extract_image_text(image)
                    method = "ocr"

                pages.append({
                    "page": number,
                    "text": text,
                    "extraction_method": method
                })

        finally:
            pdf.close()

    else:

        image = Image.open(file_path)

        try:

            for number, frame in enumerate(
                ImageSequence.Iterator(image),
                start=1
            ):

                text = extract_image_text(frame)

                pages.append({
                    "page": number,
                    "text": text,
                    "extraction_method": "ocr"
                })

        finally:
            image.close()

    total_text = "\n".join(
        page["text"] for page in pages
    )

    return {
        "filename": Path(file_path).name,
        "total_pages": len(pages),
        "total_characters": len(total_text),
        "pages": pages
    }


# Background processing

def process_document(document_id):

    document = get_document(document_id)

    if not document:
        return

    try:
        update_status(document_id, "processing")

        log_processing_history(
            document_id=document_id,
            action="processing_started",
            status="processing",
            message="Document processing started."
        )

        file_path = Path(document.file_path)
        extension = file_path.suffix.lower()

        if not file_path.exists():
            raise FileNotFoundError("Uploaded document not found.")

        # Extract text and metadata from the uploaded document.
        extracted_data = extract_document_content(file_path, extension)

        # Combine extracted page text to create one document-level embedding.
        full_text = "\n".join(
            page["text"]
            for page in extracted_data["pages"]
            if page.get("text", "").strip()
        ).strip()

        embedding_vector = generate_embedding(full_text) if full_text else None

        # Save extracted content and its embedding in one database transaction.
        db = SessionLocal()
        try:
            document = db.query(Document).filter(
                Document.id == document_id
            ).first()

            if not document:
                raise ValueError("Document record not found during processing.")

            document.status = "completed"
            document.extracted_data = extracted_data
            document.error_message = None
            document.updated_at = current_time()

            existing_embedding = db.query(DocumentEmbedding).filter(
                DocumentEmbedding.document_id == document_id
            ).first()

            if embedding_vector is not None:
                if existing_embedding:
                    existing_embedding.content = full_text
                    existing_embedding.embedding = embedding_vector
                else:
                    db.add(DocumentEmbedding(
                        document_id=document_id,
                        content=full_text,
                        embedding=embedding_vector
                    ))
            elif existing_embedding:
                # Remove an old embedding if a reprocessed file has no text.
                db.delete(existing_embedding)

            db.commit()

        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

        log_processing_history(
            document_id=document_id,
            action="processing_completed",
            status="completed",
            message="Document processing and embedding generation completed.",
            details={
                "total_pages": extracted_data["total_pages"],
                "total_characters": extracted_data["total_characters"],
                "embedding_generated": embedding_vector is not None,
                "embedding_dimensions": len(embedding_vector) if embedding_vector is not None else 0
            }
        )

    except Exception as error:
        update_status(document_id, "failed", str(error))

        log_processing_history(
            document_id=document_id,
            action="processing_failed",
            status="failed",
            message=str(error)
        )


# Request model

class CorrectionRequest(BaseModel):
    corrections: dict[str, Any] = Field(min_length=1)


# 1. List uploaded documents

@router.get("/")
async def list_documents(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    """Return uploaded documents from the database, newest first."""
    db = SessionLocal()

    try:
        total = db.query(Document).count()

        rows = (
            db.query(Document)
            .order_by(Document.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        results = [
            {
                "id": row.id,
                "filename": row.filename,
                "status": row.status,
                "error_message": row.error_message,
                "created_at": row.created_at,
                "updated_at": row.updated_at
            }
            for row in rows
        ]

        return {
            "status": "success",
            "total_documents": total,
            "results": results
        }

    finally:
        db.close()


# 2. Upload document

@router.post("/upload", status_code=202)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):

    filename = Path(file.filename or "unknown").name
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format."
        )

    content = await file.read(MAX_FILE_SIZE + 1)
    await file.close()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Empty file."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File exceeds 20 MB."
        )

    document_id = str(uuid.uuid4())
    saved_filename = f"{document_id}{extension}"
    file_path = UPLOAD_DIR / saved_filename

    try:

        file_path.write_bytes(content)

        if extension == ".pdf":

            if not content.startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid PDF file."
                )

        else:

            try:
                with Image.open(io.BytesIO(content)) as image:
                    image.verify()

            except Exception:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid image file."
                )

        db = SessionLocal()

        try:

            document = Document(
                id=document_id,
                filename=filename,
                file_path=str(file_path),
                status="queued",
                corrections={}
            )

            db.add(document)
            db.commit()

        finally:
            db.close()

        log_processing_history(
            document_id=document_id,
            action="document_uploaded",
            status="queued",
            message="Document uploaded successfully.",
            details={
                "filename": filename,
                "file_type": extension,
                "file_size": len(content)
            }
        )

        background_tasks.add_task(
            process_document,
            document_id
        )

        return {
            "status": "accepted",
            "document_id": document_id,
            "filename": filename,
            "processing_status": "queued",
            "message": "Document uploaded successfully."
        }

    except HTTPException:
        file_path.unlink(missing_ok=True)
        raise

    except Exception:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Document upload failed."
        )


# 2. Processing status

@router.get("/{document_id}/status")
async def get_processing_status(document_id: str):

    document = get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    return {
        "document_id": document_id,
        "filename": document.filename,
        "status": document.status,
        "error_message": document.error_message,
        "updated_at": document.updated_at
    }


# 3. Extracted results

@router.get("/{document_id}/result")
async def get_extracted_result(document_id: str):

    document = get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document.status != "completed":
        raise HTTPException(
            status_code=409,
            detail="Document processing is not completed."
        )

    return {
        "status": "success",
        "document_id": document_id,
        "extracted_data": document.extracted_data,
        "corrections": document.corrections or {}
    }


# 4. Document search

@router.get("/search")
async def search_documents(
    q: str = Query(min_length=1, max_length=200)
):

    search_term = f"%{q}%"

    db = SessionLocal()

    try:

        rows = db.query(Document).filter(
            or_(
                Document.filename.ilike(search_term),
                cast(Document.extracted_data, Text).ilike(search_term)
            )
        ).order_by(
            Document.created_at.desc()
        ).limit(100).all()

        results = [
            {
                "id": row.id,
                "filename": row.filename,
                "status": row.status,
                "created_at": row.created_at,
                "updated_at": row.updated_at
            }
            for row in rows
        ]

        return {
            "status": "success",
            "query": q,
            "total_results": len(results),
            "results": results
        }

    finally:
        db.close()


# 5. Semantic document search

@router.get("/semantic-search")
async def semantic_search_documents(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=10, ge=1, le=100)
):
    """Find documents by meaning using locally generated sentence embeddings."""

    try:
        query_embedding = generate_embedding(q)
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to generate query embedding: {error}"
        )

    db = SessionLocal()
    try:
        rows = db.query(DocumentEmbedding, Document).join(
            Document,
            Document.id == DocumentEmbedding.document_id
        ).filter(
            Document.status == "completed"
        ).all()

        scored_results = []
        for stored_embedding, document in rows:
            try:
                score = calculate_similarity(
                    query_embedding,
                    stored_embedding.embedding
                )
            except (TypeError, ValueError):
                # Ignore malformed or incompatible stored vectors.
                continue

            scored_results.append({
                "document_id": document.id,
                "filename": document.filename,
                "status": document.status,
                "similarity_score": round(float(score), 4),
                "matched_text": stored_embedding.content[:500],
                "created_at": document.created_at
            })

        scored_results.sort(
            key=lambda item: item["similarity_score"],
            reverse=True
        )
        results = scored_results[:limit]

        return {
            "status": "success",
            "query": q,
            "total_results": len(results),
            "results": results
        }

    finally:
        db.close()


# 6. Manual corrections

@router.patch("/{document_id}/corrections")
async def correct_document(
    document_id: str,
    request: CorrectionRequest
):

    db = SessionLocal()

    try:

        document = db.query(Document).filter(
            Document.id == document_id
        ).first()

        if not document:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        if document.status != "completed":
            raise HTTPException(
                status_code=409,
                detail="Document must be processed first."
            )

        existing = document.corrections or {}
        updated = {**existing, **request.corrections}

        document.corrections = updated
        document.updated_at = current_time()

        db.commit()

        log_processing_history(
            document_id=document_id,
            action="manual_correction",
            status="completed",
            message="Manual corrections saved.",
            details={
                "corrected_fields": list(request.corrections.keys())
            }
        )

        return {
            "status": "success",
            "document_id": document_id,
            "corrections": updated,
            "message": "Manual corrections saved."
        }

    finally:
        db.close()


# 7. Failed-job reprocessing

@router.post("/{document_id}/reprocess", status_code=202)
async def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks
):

    document = get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document.status != "failed":
        raise HTTPException(
            status_code=409,
            detail="Only failed documents can be reprocessed."
        )

    file_path = Path(document.file_path)

    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Original uploaded file not found."
        )

    update_status(document_id, "queued")

    log_processing_history(
        document_id=document_id,
        action="reprocessing_requested",
        status="queued",
        message="Document reprocessing requested."
    )

    background_tasks.add_task(
        process_document,
        document_id
    )

    return {
        "status": "accepted",
        "document_id": document_id,
        "processing_status": "queued",
        "message": "Document reprocessing started."
    }


# 8. Existing synchronous extraction endpoint

@router.post("/extract")
async def extract_document_text(
    file: UploadFile = File(...)
):

    filename = Path(file.filename or "unknown").name
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format."
        )

    content = await file.read(MAX_FILE_SIZE + 1)
    await file.close()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Empty file."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File exceeds 20 MB."
        )

    temporary_path = UPLOAD_DIR / f"temp_{uuid.uuid4()}{extension}"

    try:

        temporary_path.write_bytes(content)

        if extension == ".pdf":

            if not content.startswith(b"%PDF-"):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid PDF file."
                )

        else:

            try:
                with Image.open(io.BytesIO(content)) as image:
                    image.verify()

            except Exception:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid image file."
                )

        result = extract_document_content(
            temporary_path,
            extension
        )

        result["filename"] = filename
        result["status"] = "success"

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to process document."
        )

    finally:
        temporary_path.unlink(missing_ok=True)
