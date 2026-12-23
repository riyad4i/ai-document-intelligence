
import io

import pymupdf
import pytest

from PIL import Image
from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.app.document as document_module


app = FastAPI()
app.include_router(document_module.router)

client = TestClient(app)


def create_test_pdf():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((50, 50), "Invoice Number: INV-1001")
    content = pdf.tobytes()
    pdf.close()
    return content


def create_test_image():
    image = Image.new("RGB", (200, 100), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_extract_image_text(monkeypatch):
    monkeypatch.setattr(
        document_module.pytesseract,
        "image_to_string",
        lambda image, lang: "Sample OCR Text"
    )

    image = Image.new("RGB", (100, 100), "white")

    result = document_module.extract_image_text(image)

    assert result == "Sample OCR Text"


def test_extract_digital_pdf(tmp_path):
    pdf_path = tmp_path / "sample.pdf"
    pdf_path.write_bytes(create_test_pdf())

    result = document_module.extract_document_content(
        pdf_path,
        ".pdf"
    )

    assert result["filename"] == "sample.pdf"
    assert result["total_pages"] == 1
    assert result["total_characters"] > 0
    assert "INV-1001" in result["pages"][0]["text"]
    assert result["pages"][0]["extraction_method"] == "digital"


def test_extract_scanned_pdf_with_ocr(tmp_path, monkeypatch):
    pdf = pymupdf.open()
    pdf.new_page()
    pdf_path = tmp_path / "scanned.pdf"
    pdf.save(pdf_path)
    pdf.close()

    monkeypatch.setattr(
        document_module,
        "extract_image_text",
        lambda image: "Scanned invoice text"
    )

    result = document_module.extract_document_content(
        pdf_path,
        ".pdf"
    )

    assert result["total_pages"] == 1
    assert result["pages"][0]["text"] == "Scanned invoice text"
    assert result["pages"][0]["extraction_method"] == "ocr"


def test_extract_image_document(tmp_path, monkeypatch):
    image_path = tmp_path / "sample.png"
    Image.new("RGB", (200, 100), "white").save(image_path)

    monkeypatch.setattr(
        document_module,
        "extract_image_text",
        lambda image: "Image OCR result"
    )

    result = document_module.extract_document_content(
        image_path,
        ".png"
    )

    assert result["filename"] == "sample.png"
    assert result["total_pages"] == 1
    assert result["pages"][0]["text"] == "Image OCR result"
    assert result["pages"][0]["extraction_method"] == "ocr"


def test_upload_unsupported_file():
    response = client.post(
        "/documents/extract",
        files={
            "file": (
                "sample.txt",
                b"Some text",
                "text/plain"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Unsupported file format."


def test_upload_invalid_pdf():
    response = client.post(
        "/documents/extract",
        files={
            "file": (
                "invalid.pdf",
                b"This is not a PDF file",
                "application/pdf"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid PDF file."


def test_upload_empty_file():
    response = client.post(
        "/documents/extract",
        files={
            "file": (
                "empty.pdf",
                b"",
                "application/pdf"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Empty file."
