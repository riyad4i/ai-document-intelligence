
import json
import os
import time
from pathlib import Path
from decimal import Decimal, InvalidOperation

# Configure a local test database before importing backend modules.
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite:///./evaluation_test.db"
)

from backend.app.invoice import extract_invoice_data


BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "evaluation_dataset.json"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_PATH = RESULTS_DIR / "evaluation_results.json"

FIELDS = [
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total"
]


def normalize(value):
    if value is None:
        return None

    value = str(value).strip()

    try:
        return str(Decimal(value).normalize())
    except (InvalidOperation, ValueError):
        return value.casefold()


def evaluate():

    with open(DATASET_PATH, "r", encoding="utf-8") as file:
        dataset = json.load(file)

    samples = dataset["samples"]

    total_fields = 0
    correct_fields = 0
    successful_documents = 0
    failed_documents = 0
    total_processing_time = 0

    sample_results = []

    for sample in samples:

        start_time = time.perf_counter()

        try:
            extracted = extract_invoice_data(sample["text"])

            processing_time = time.perf_counter() - start_time
            total_processing_time += processing_time

            expected = sample["expected"]
            matched_fields = 0
            field_results = {}

            for field in FIELDS:

                expected_value = expected.get(field)
                actual_value = extracted.get(field)

                matched = (
                    normalize(expected_value)
                    == normalize(actual_value)
                )

                total_fields += 1

                if matched:
                    correct_fields += 1
                    matched_fields += 1

                field_results[field] = {
                    "expected": expected_value,
                    "actual": actual_value,
                    "matched": matched
                }

            document_success = matched_fields == len(FIELDS)

            if document_success:
                successful_documents += 1

            sample_results.append({
                "id": sample["id"],
                "status": "success",
                "document_success": document_success,
                "matched_fields": matched_fields,
                "total_fields": len(FIELDS),
                "processing_time_seconds": round(
                    processing_time, 6
                ),
                "field_results": field_results
            })

        except Exception as error:

            processing_time = time.perf_counter() - start_time
            total_processing_time += processing_time
            failed_documents += 1

            sample_results.append({
                "id": sample["id"],
                "status": "failed",
                "error": str(error),
                "processing_time_seconds": round(
                    processing_time, 6
                )
            })

    total_documents = len(samples)

    accuracy = (
        correct_fields / total_fields * 100
        if total_fields else 0
    )

    success_rate = (
        successful_documents / total_documents * 100
        if total_documents else 0
    )

    failure_rate = (
        failed_documents / total_documents * 100
        if total_documents else 0
    )

    average_processing_time = (
        total_processing_time / total_documents
        if total_documents else 0
    )

    results = {
        "dataset_name": dataset["dataset_name"],
        "total_documents": total_documents,
        "total_fields": total_fields,
        "correct_fields": correct_fields,
        "incorrect_fields": total_fields - correct_fields,
        "extraction_accuracy_percent": round(accuracy, 2),
        "successful_documents": successful_documents,
        "failed_documents": failed_documents,
        "document_success_rate_percent": round(
            success_rate, 2
        ),
        "failure_rate_percent": round(failure_rate, 2),
        "total_processing_time_seconds": round(
            total_processing_time, 6
        ),
        "average_processing_time_seconds": round(
            average_processing_time, 6
        ),
        "sample_results": sample_results
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    with open(RESULTS_PATH, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=4, ensure_ascii=False)

    print("\n===== EVALUATION RESULTS =====")
    print(f"Total documents: {total_documents}")
    print(f"Total fields: {total_fields}")
    print(f"Correct fields: {correct_fields}")
    print(f"Extraction accuracy: {accuracy:.2f}%")
    print(f"Successful documents: {successful_documents}")
    print(f"Failed documents: {failed_documents}")
    print(f"Document success rate: {success_rate:.2f}%")
    print(f"Failure rate: {failure_rate:.2f}%")
    print(
        f"Average processing time: "
        f"{average_processing_time:.6f} seconds"
    )
    print(f"\nResults saved to: {RESULTS_PATH}")


if __name__ == "__main__":
    evaluate()
