
import io
import json
import sqlite3
import uuid

from pathlib import Path
from datetime import datetime, timezone

import pymupdf
import pytesseract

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
from typing import Any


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

DATABASE_PATH = DATA_DIR / "documents.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# Database
def get_connection():
    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                extracted_data TEXT,
                corrections TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_documents_status
            ON documents(status)
        """)


initialize_database()


def current_time():
    return datetime.now(timezone.utc).isoformat()


def get_document(document_id):

    with get_connection() as connection:

        row = connection.execute(
            "SELECT * FROM documents WHERE id = ?",
            (document_id,)
        ).fetchone()

    return dict(row) if row else None


def update_status(document_id, status, error=None):

    with get_connection() as connection:

        connection.execute(
            """
            UPDATE documents
            SET status = ?,
                error_message = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (status, error, current_time(), document_id)
        )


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

        file_path = Path(document["file_path"])
        extension = file_path.suffix.lower()

        if not file_path.exists():
            raise FileNotFoundError(
                "Uploaded document not found."
            )

        extracted_data = extract_document_content(
            file_path,
            extension
        )

        with get_connection() as connection:

            connection.execute(
                """
                UPDATE documents
                SET status = ?,
                    extracted_data = ?,
                    error_message = NULL,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    "completed",
                    json.dumps(extracted_data),
                    current_time(),
                    document_id
                )
            )

    except Exception as error:

        update_status(
            document_id,
            "failed",
            str(error)
        )


# Request models
class CorrectionRequest(BaseModel):

    corrections: dict[str, Any] = Field(
        min_length=1
    )


# 1. Upload document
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

        now = current_time()

        with get_connection() as connection:

            connection.execute(
                """
                INSERT INTO documents (
                    id,
                    filename,
                    file_path,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    filename,
                    str(file_path),
                    "queued",
                    now,
                    now
                )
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
        "filename": document["filename"],
        "status": document["status"],
        "error_message": document["error_message"],
        "updated_at": document["updated_at"]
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

    if document["status"] != "completed":
        raise HTTPException(
            status_code=409,
            detail="Document processing is not completed."
        )

    extracted_data = json.loads(
        document["extracted_data"]
    )

    corrections = json.loads(
        document["corrections"] or "{}"
    )

    return {
        "status": "success",
        "document_id": document_id,
        "extracted_data": extracted_data,
        "corrections": corrections
    }


# 4. Document search
@router.get("/search")
async def search_documents(
    q: str = Query(min_length=1, max_length=200)
):

    search_term = f"%{q}%"

    with get_connection() as connection:

        rows = connection.execute(
            """
            SELECT id, filename, status,
                   created_at, updated_at
            FROM documents
            WHERE filename LIKE ?
               OR extracted_data LIKE ?
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (search_term, search_term)
        ).fetchall()

    return {
        "status": "success",
        "query": q,
        "total_results": len(rows),
        "results": [dict(row) for row in rows]
    }


# 5. Manual corrections
@router.patch("/{document_id}/corrections")
async def correct_document(
    document_id: str,
    request: CorrectionRequest
):

    document = get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found."
        )

    if document["status"] != "completed":
        raise HTTPException(
            status_code=409,
            detail="Document must be processed first."
        )

    existing = json.loads(
        document["corrections"] or "{}"
    )

    existing.update(request.corrections)

    with get_connection() as connection:

        connection.execute(
            """
            UPDATE documents
            SET corrections = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                json.dumps(existing),
                current_time(),
                document_id
            )
        )

    return {
        "status": "success",
        "document_id": document_id,
        "corrections": existing,
        "message": "Manual corrections saved."
    }


# 6. Failed-job reprocessing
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

    if document["status"] != "failed":
        raise HTTPException(
            status_code=409,
            detail="Only failed documents can be reprocessed."
        )

    file_path = Path(document["file_path"])

    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Original uploaded file not found."
        )

    update_status(
        document_id,
        "queued"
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


# Existing synchronous extraction endpoint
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
