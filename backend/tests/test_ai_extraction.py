
import json

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openai import OpenAIError

import backend.app.ai_extraction as ai_module


app = FastAPI()
app.include_router(ai_module.router)

client = TestClient(app)


class MockAIResponse:
    def __init__(self, output_text):
        self.output_text = output_text


class MockResponses:
    def __init__(self, output_text=None, error=None):
        self.output_text = output_text
        self.error = error

    def create(self, **kwargs):
        if self.error:
            raise self.error

        return MockAIResponse(self.output_text)


class MockOpenAIClient:
    def __init__(self, output_text=None, error=None):
        self.responses = MockResponses(
            output_text=output_text,
            error=error
        )


def test_ai_extraction_success(monkeypatch):
    expected_data = {
        "document_type": "invoice",
        "supplier_name": "ABC Technologies",
        "customer_name": "XYZ Company",
        "invoice_number": "INV-1001",
        "invoice_date": "2026-12-20",
        "currency": "USD",
        "subtotal": 1000,
        "tax": 100,
        "total": 1100,
        "line_items": [],
        "validation": {
            "requires_review": False,
            "issues": []
        }
    }

    monkeypatch.setattr(
        ai_module,
        "client",
        MockOpenAIClient(
            output_text=json.dumps(expected_data)
        )
    )

    response = client.post(
        "/ai/extract",
        json={"text": "Invoice INV-1001, Total $1100"}
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "success"
    assert result["extraction_method"] == "ai"
    assert result["data"]["invoice_number"] == "INV-1001"
    assert result["data"]["total"] == 1100


def test_ai_extraction_without_api_key(monkeypatch):
    monkeypatch.setattr(ai_module, "client", None)

    response = client.post(
        "/ai/extract",
        json={"text": "Sample invoice"}
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "OpenAI API key is not configured."
    )


def test_ai_invalid_json_response(monkeypatch):
    monkeypatch.setattr(
        ai_module,
        "client",
        MockOpenAIClient(
            output_text="This is not valid JSON"
        )
    )

    response = client.post(
        "/ai/extract",
        json={"text": "Sample invoice"}
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "AI returned invalid JSON."
    )


def test_ai_api_failure(monkeypatch):
    monkeypatch.setattr(
        ai_module,
        "client",
        MockOpenAIClient(
            error=OpenAIError("Simulated API failure")
        )
    )

    response = client.post(
        "/ai/extract",
        json={"text": "Sample invoice"}
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "AI extraction request failed."
    )


def test_ai_empty_text_validation():
    response = client.post(
        "/ai/extract",
        json={"text": ""}
    )

    assert response.status_code == 422
