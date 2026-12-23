
import json
import os

from openai import OpenAI, OpenAIError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field


router = APIRouter(
    prefix="/ai",
    tags=["AI Extraction"]
)

api_key = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=api_key) if api_key else None


class AIExtractionRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000000)


@router.post("/extract")
async def ai_extract_document(request: AIExtractionRequest):

    if client is None:
        raise HTTPException(
            status_code=500,
            detail="OpenAI API key is not configured."
        )

    prompt = f"""
Extract structured information from the following document.

Return valid JSON with these fields:

{{
    "document_type": "",
    "supplier_name": null,
    "customer_name": null,
    "invoice_number": null,
    "invoice_date": null,
    "currency": null,
    "subtotal": null,
    "tax": null,
    "total": null,
    "line_items": [],
    "validation": {{
        "requires_review": false,
        "issues": []
    }}
}}

Rules:
- Never invent missing information.
- Use null for unavailable values.
- Extract line items when available.
- Check subtotal + tax against total.
- If information is missing or inconsistent,
  add an issue and set requires_review to true.
- Return JSON only.

DOCUMENT:
{request.text}
"""

    try:
        response = client.responses.create(
            model="gpt-6",
            input=prompt
        )

        extracted_data = json.loads(response.output_text)

        return {
            "status": "success",
            "extraction_method": "ai",
            "data": extracted_data
        }

    except json.JSONDecodeError:
        raise HTTPException(
            status_code=502,
            detail="AI returned invalid JSON."
        )

    except OpenAIError:
        raise HTTPException(
            status_code=502,
            detail="AI extraction request failed."
        )
