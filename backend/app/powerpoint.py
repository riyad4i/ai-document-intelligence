
import io
from pptx import Presentation
from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter(
    prefix="/powerpoint",
    tags=["PowerPoint"]
)

MAX_FILE_SIZE = 20 * 1024 * 1024


@router.post("/extract")
async def extract_powerpoint(file: UploadFile = File(...)):

    if not file.filename.lower().endswith(".pptx"):
        raise HTTPException(
            400, "Only PPTX files are allowed."
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds 20 MB.")

    if not content.startswith(b"PK"):
        raise HTTPException(400, "Invalid PPTX file.")

    try:
        presentation = Presentation(io.BytesIO(content))

        slides = []

        for slide_number, slide in enumerate(
            presentation.slides, start=1
        ):
            slide_text = []

            for shape in slide.shapes:
                if shape.has_text_frame:
                    text = shape.text.strip()

                    if text:
                        slide_text.append(text)

                if shape.has_table:
                    for row in shape.table.rows:
                        cells = [
                            cell.text.strip()
                            for cell in row.cells
                        ]
                        slide_text.append(" | ".join(cells))

            slides.append({
                "slide": slide_number,
                "text": slide_text
            })

        total_text = "\n".join(
            text
            for slide in slides
            for text in slide["text"]
        )

        return {
            "filename": file.filename,
            "total_slides": len(slides),
            "total_characters": len(total_text),
            "slides": slides,
            "status": "success"
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            500, "Unable to process PowerPoint file."
        )

    finally:
        await file.close()
