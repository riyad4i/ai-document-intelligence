
import io
import pytesseract
from PIL import Image, UnidentifiedImageError
from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter(
    prefix="/images",
    tags=["Image OCR"]
)

MAX_FILE_SIZE = 20 * 1024 * 1024

ALLOWED_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tiff", ".bmp")


@router.post("/extract")
async def extract_image_text(file: UploadFile = File(...)):

    filename = file.filename.lower()

    if not filename.endswith(ALLOWED_EXTENSIONS):
        raise HTTPException(
            400, "Unsupported image format."
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds 20 MB.")

    try:
        image = Image.open(io.BytesIO(content))
        image.verify()

        image = Image.open(io.BytesIO(content))
        image = image.convert("RGB")

        extracted_text = pytesseract.image_to_string(
            image,
            config="--psm 3"
        )

        return {
            "filename": file.filename,
            "image_format": image.format or "RGB",
            "width": image.width,
            "height": image.height,
            "total_characters": len(extracted_text),
            "extracted_text": extracted_text.strip(),
            "status": "success"
        }

    except UnidentifiedImageError:
        raise HTTPException(400, "Invalid image file.")

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            500, "Unable to process image."
        )

    finally:
        await file.close()
