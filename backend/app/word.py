
import io
from docx import Document
from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter(prefix="/word", tags=["Word Documents"])

MAX_FILE_SIZE = 20 * 1024 * 1024


@router.post("/extract")
async def extract_word_text(file: UploadFile = File(...)):

    if not file.filename.lower().endswith(".docx"):
        raise HTTPException(
            400, "Only DOCX files are allowed."
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds 20 MB.")

    if not content.startswith(b"PK"):
        raise HTTPException(400, "Invalid DOCX file.")

    try:
        document = Document(io.BytesIO(content))

        paragraphs = [
            p.text for p in document.paragraphs if p.text.strip()
        ]

        tables = []

        for table in document.tables:
            rows = []

            for row in table.rows:
                rows.append([
                    cell.text.strip() for cell in row.cells
                ])

            tables.append(rows)

        total_text = "\n".join(paragraphs)

        return {
            "filename": file.filename,
            "total_paragraphs": len(paragraphs),
            "total_tables": len(tables),
            "total_characters": len(total_text),
            "paragraphs": paragraphs,
            "tables": tables,
            "status": "success"
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            500, "Unable to process Word document."
        )

    finally:
        await file.close()
