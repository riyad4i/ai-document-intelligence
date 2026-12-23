
import os

# Set a test database URL before importing the backend modules.
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_invoice.db")

from backend.app.invoice import (
    extract_invoice_data,
    parse_amount,
    validate_invoice,
)


def test_extract_invoice_data():
    text = """
    Invoice Number: INV-1001
    Invoice Date: 2026-12-20
    Supplier: ABC Technologies
    Customer: XYZ Company
    Subtotal: $1,000.00
    Tax: $100.00
    Total: $1,100.00
    """

    result = extract_invoice_data(text)

    assert result["invoice_number"] == "INV-1001"
    assert result["invoice_date"] == "2026-12-20"
    assert result["supplier_name"] == "ABC Technologies"
    assert result["customer_name"] == "XYZ Company"
    assert result["subtotal"] == "1000.00"
    assert result["tax"] == "100.00"
    assert result["total"] == "1100.00"


def test_extract_alternative_supplier_and_customer():
    text = """
    Invoice No: INV-200
    Invoice Date: 2026-12-20
    Vendor: Test Vendor
    Bill To: Test Customer
    Subtotal: 500
    Tax: 50
    Total: 550
    """

    result = extract_invoice_data(text)

    assert result["supplier_name"] == "Test Vendor"
    assert result["customer_name"] == "Test Customer"


def test_parse_amount():
    assert parse_amount("$1,250.50") == 1250.50
    assert parse_amount("500") == 500
    assert parse_amount(None) is None


def test_parse_invalid_amount():
    assert parse_amount("invalid") is None


def test_validate_valid_invoice():
    data = {
        "invoice_number": "INV-1001",
        "invoice_date": "2026-12-20",
        "supplier_name": "ABC Technologies",
        "customer_name": "XYZ Company",
        "subtotal": "1000.00",
        "tax": "100.00",
        "total": "1100.00",
    }

    issues = validate_invoice(data)

    assert issues == []


def test_validate_missing_required_fields():
    data = {}

    issues = validate_invoice(data)

    assert len(issues) == 7
    assert all(issue["type"] == "missing_field" for issue in issues)


def test_validate_negative_amount():
    data = {
        "invoice_number": "INV-1001",
        "invoice_date": "2026-12-20",
        "supplier_name": "ABC Technologies",
        "customer_name": "XYZ Company",
        "subtotal": "-100",
        "tax": "10",
        "total": "-90",
    }

    issues = validate_invoice(data)

    assert any(issue["type"] == "negative_value" for issue in issues)


def test_validate_calculation_mismatch():
    data = {
        "invoice_number": "INV-1001",
        "invoice_date": "2026-12-20",
        "supplier_name": "ABC Technologies",
        "customer_name": "XYZ Company",
        "subtotal": "1000",
        "tax": "100",
        "total": "1200",
    }

    issues = validate_invoice(data)

    assert any(
        issue["type"] == "calculation_mismatch"
        for issue in issues
    )
