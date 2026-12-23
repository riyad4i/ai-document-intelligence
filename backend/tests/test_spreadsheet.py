
import io

import pandas as pd
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.app.spreadsheet as spreadsheet_module


app = FastAPI()
app.include_router(spreadsheet_module.router)

client = TestClient(app)


def test_extract_csv_success():
    csv_content = b"name,age\nRiyad,25\nJohn,30"

    response = client.post(
        "/spreadsheets/extract",
        files={
            "file": (
                "sample.csv",
                csv_content,
                "text/csv"
            )
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "success"
    assert result["total_rows"] == 2
    assert result["total_columns"] == 2
    assert result["columns"] == ["name", "age"]
    assert result["data"][0]["name"] == "Riyad"


def test_extract_excel_success():
    df = pd.DataFrame({
        "name": ["Riyad", "John"],
        "age": [25, 30]
    })

    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)

    response = client.post(
        "/spreadsheets/extract",
        files={
            "file": (
                "sample.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "success"
    assert result["total_rows"] == 2
    assert result["total_columns"] == 2
    assert result["columns"] == ["name", "age"]


def test_unsupported_file_format():
    response = client.post(
        "/spreadsheets/extract",
        files={
            "file": (
                "sample.pdf",
                b"PDF content",
                "application/pdf"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Only Excel and CSV files are allowed."
    )


def test_empty_file():
    response = client.post(
        "/spreadsheets/extract",
        files={
            "file": (
                "empty.csv",
                b"",
                "text/csv"
            )
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Uploaded file is empty."
    )


def test_file_exceeds_size_limit(monkeypatch):
    monkeypatch.setattr(
        spreadsheet_module,
        "MAX_FILE_SIZE",
        10
    )

    response = client.post(
        "/spreadsheets/extract",
        files={
            "file": (
                "large.csv",
                b"name,age\nRiyad,25",
                "text/csv"
            )
        }
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "File exceeds 20 MB."


def test_invalid_csv_processing(monkeypatch):

    def mock_read_csv(*args, **kwargs):
        raise ValueError("Simulated CSV parsing failure")

    monkeypatch.setattr(
        spreadsheet_module.pd,
        "read_csv",
        mock_read_csv
    )

    response = client.post(
        "/spreadsheets/extract",
        files={
            "file": (
                "invalid.csv",
                b"name,age\nRiyad,25",
                "text/csv"
            )
        }
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to process spreadsheet."
    )
