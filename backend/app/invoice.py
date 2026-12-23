
import re
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert

from backend.database import SessionLocal
from .models import InvoiceRegistry, ValidationError, Document


router = APIRouter(
    prefix="/invoices",
    tags=["Invoice Extraction"]
)


# Request model
class InvoiceRequest(BaseModel):
    text: str = Field(..., min_length=1)
    document_id: str | None = None


# Extract field using regex
def extract_field(text, patterns):
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


# Convert extracted value to Decimal
def parse_amount(value):
    if value is None:
        return None

    cleaned = re.sub(r"[$,\s]", "", str(value))

    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


# Invoice information extraction
def extract_invoice_data(text):

    invoice_number = extract_field(text, [
        r"(?m)^[ \t]*Invoice[ \t]*(?:Number|No\.?|#)[ \t]*[:\-]?[ \t]*([A-Za-z0-9\-\/]+)"
    ])

    invoice_date = extract_field(text, [
        r"(?m)^[ \t]*Invoice[ \t]*Date[ \t]*[:\-]?[ \t]*([^\n\r]+)"
    ])

    supplier_name = extract_field(text, [
        r"(?m)^[ \t]*Supplier[ \t]*[:\-]?[ \t]*([^\n\r]+)",
        r"(?m)^[ \t]*Vendor[ \t]*[:\-]?[ \t]*([^\n\r]+)"
    ])

    customer_name = extract_field(text, [
        r"(?m)^[ \t]*Customer[ \t]*[:\-]?[ \t]*([^\n\r]+)",
        r"(?m)^[ \t]*Bill[ \t]*To[ \t]*[:\-]?[ \t]*([^\n\r]+)"
    ])

    subtotal_raw = extract_field(text, [
        r"(?m)^[ \t]*Subtotal[ \t]*[:\-]?[ \t]*\$?[ \t]*([\d,]+(?:\.\d{1,2})?)"
    ])

    tax_raw = extract_field(text, [
        r"(?m)^[ \t]*Tax[ \t]*[:\-]?[ \t]*\$?[ \t]*([\d,]+(?:\.\d{1,2})?)"
    ])

    total_raw = extract_field(text, [
        r"(?m)^[ \t]*Total[ \t]*[:\-]?[ \t]*\$?[ \t]*([\d,]+(?:\.\d{1,2})?)"
    ])

    subtotal = parse_amount(subtotal_raw)
    tax = parse_amount(tax_raw)
    total = parse_amount(total_raw)

    return {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "supplier_name": supplier_name,
        "customer_name": customer_name,
        "subtotal": str(subtotal) if subtotal is not None else None,
        "tax": str(tax) if tax is not None else None,
        "total": str(total) if total is not None else None,
        "line_items": []
    }


# Duplicate detection using PostgreSQL
def check_duplicate(invoice_number, supplier_name):

    if not invoice_number:
        return False

    supplier = (supplier_name or "unknown").strip().casefold()
    number = invoice_number.strip().casefold()

    invoice_key = f"{supplier}|{number}"

    db = SessionLocal()

    try:
        statement = (
            insert(InvoiceRegistry)
            .values(
                invoice_key=invoice_key,
                invoice_number=invoice_number,
                supplier_name=supplier_name
            )
            .on_conflict_do_nothing(
                index_elements=["invoice_key"]
            )
            .returning(InvoiceRegistry.id)
        )

        result = db.execute(statement)
        inserted_id = result.scalar_one_or_none()

        db.commit()

        return inserted_id is None

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# Invoice validation
def validate_invoice(data):

    issues = []

    required_fields = [
        "invoice_number",
        "invoice_date",
        "supplier_name",
        "customer_name",
        "subtotal",
        "tax",
        "total"
    ]

    for field in required_fields:
        if not data.get(field):
            issues.append({
                "type": "missing_field",
                "field": field,
                "message": f"Missing required field: {field}",
                "expected": "A valid value",
                "actual": None
            })

    numeric_fields = ["subtotal", "tax", "total"]

    for field in numeric_fields:
        value = data.get(field)

        if value is not None:
            amount = parse_amount(value)

            if amount is None:
                issues.append({
                    "type": "invalid_numeric_value",
                    "field": field,
                    "message": f"Invalid numeric value in {field}",
                    "expected": "A valid number",
                    "actual": value
                })

            elif amount < 0:
                issues.append({
                    "type": "negative_value",
                    "field": field,
                    "message": f"Negative value found in {field}",
                    "expected": "Zero or a positive number",
                    "actual": value
                })

    subtotal = parse_amount(data.get("subtotal"))
    tax = parse_amount(data.get("tax"))
    total = parse_amount(data.get("total"))

    if subtotal is not None and tax is not None and total is not None:

        calculated_total = subtotal + tax

        if calculated_total != total:
            issues.append({
                "type": "calculation_mismatch",
                "field": "total",
                "message": "Subtotal plus tax does not match total",
                "expected": str(calculated_total),
                "actual": str(total)
            })

    return issues


# Save validation errors to PostgreSQL
def save_validation_errors(document_id, issues):

    if not document_id or not issues:
        return

    db = SessionLocal()

    try:
        for issue in issues:

            error = ValidationError(
                document_id=document_id,
                field_name=issue.get("field"),
                error_type=issue.get("type", "invoice_validation"),
                message=issue.get("message", "Invoice validation error"),
                expected_value=(
                    str(issue["expected"])
                    if issue.get("expected") is not None
                    else None
                ),
                actual_value=(
                    str(issue["actual"])
                    if issue.get("actual") is not None
                    else None
                )
            )

            db.add(error)

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# Invoice extraction API
@router.post("/extract")
def extract_invoice(request: InvoiceRequest):

    if request.document_id:

        db = SessionLocal()

        try:
            document = db.query(Document).filter(
                Document.id == request.document_id
            ).first()

            if not document:
                raise HTTPException(
                    status_code=404,
                    detail="Document not found"
                )

        finally:
            db.close()

    try:
        extracted_data = extract_invoice_data(request.text)

        issues = validate_invoice(extracted_data)

        duplicate = check_duplicate(
            extracted_data.get("invoice_number"),
            extracted_data.get("supplier_name")
        )

        if duplicate:
            issues.append({
                "type": "duplicate_invoice",
                "field": "invoice_number",
                "message": "Duplicate invoice detected",
                "expected": "A unique invoice",
                "actual": extracted_data.get("invoice_number")
            })

        save_validation_errors(
            request.document_id,
            issues
        )

        return {
            "success": True,
            "duplicate": duplicate,
            "extracted_data": extracted_data,
            "validation": {
                "valid": len(issues) == 0,
                "issues": issues,
                "issue_count": len(issues)
            }
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Invoice processing failed: {str(e)}"
        )
