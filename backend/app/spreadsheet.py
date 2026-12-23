
import io
import pandas as pd

from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter(prefix="/spreadsheets", tags=["Spreadsheets"])

MAX_FILE_SIZE = 20 * 1024 * 1024


@router.post("/extract")
async def extract_spreadsheet(file: UploadFile = File(...)):

    filename = file.filename.lower()

    if not filename.endswith((".xlsx", ".xls", ".csv")):
        raise HTTPException(
            400, "Only Excel and CSV files are allowed."
        )

    content = await file.read()

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds 20 MB.")

    if not content:
        raise HTTPException(400, "Uploaded file is empty.")

    try:
        buffer = io.BytesIO(content)

        if filename.endswith(".csv"):
            df = pd.read_csv(buffer)
        else:
            df = pd.read_excel(buffer)

        df = df.astype(object).where(pd.notna(df), None)

        return {
            "filename": file.filename,
            "total_rows": len(df),
            "total_columns": len(df.columns),
            "columns": list(df.columns),
            "data": df.to_dict(orient="records"),
            "status": "success"
        }

    except Exception:
        raise HTTPException(
            500, "Unable to process spreadsheet."
        )

    finally:
        await file.close()
