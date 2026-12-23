# AI Document Intelligence

An AI-powered document processing system built with FastAPI and React. It extracts information from documents, performs OCR, processes spreadsheets, and validates invoice data.

## Features

- PDF and image document processing
- OCR using Tesseract
- Excel and CSV data extraction
- Word and PowerPoint document processing
- AI-powered structured information extraction
- Invoice data extraction and validation
- REST API with FastAPI
- React-based frontend
- Automated testing and evaluation

## Technology Stack

**Backend:** Python, FastAPI, SQLAlchemy, PostgreSQL

**Frontend:** React, Vite

**AI & Document Processing:** OpenAI API, Tesseract OCR, PyMuPDF, Pandas, OpenPyXL

## Project Structure

```text
AI DOCUMENT SAAS/
├── backend/
│   ├── app/
│   ├── evaluation/
│   ├── tests/
│   └── database.py
├── frontend/
├── data/
├── requirements.txt
└── .gitignore
```

## Setup Instructions

### 1. Clone the Repository

```bash
git clone https://github.com/riyad4i/ai-document-intelligence.git
cd ai-document-intelligence
```

### 2. Backend Setup

Create and activate a Python virtual environment.

```bash
python -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Configure the required environment variables in a `.env` file:

```env
DATABASE_URL=your_postgresql_database_url
OPENAI_API_KEY=your_openai_api_key
```

Ensure PostgreSQL and Tesseract OCR are installed and configured.

Start the backend:

```bash
uvicorn backend.app.main:app --reload --port 8001
```

API documentation:

http://127.0.0.1:8001/docs

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Frontend URL:

http://localhost:5173

### 4. Run Automated Tests

From the project root:

```bash
pytest backend/tests -v
```

### 5. Run Evaluation

```bash
python -m backend.evaluation.evaluate
```

Evaluation results are saved in the backend evaluation results directory.

## Testing Results

- Automated test cases: 30 passed
- Failed test cases: 0
- Evaluation dataset: 5 sample documents
- Report: `backend/evaluation/TESTING_EVALUATION_REPORT.md`

*Test results are based on the development environment.*

## Author

Riyad Hossain

GitHub: https://github.com/riyad4i
