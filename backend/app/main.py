
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import models
from .document import router as document_router
from .spreadsheet import router as spreadsheet_router
from .word import router as word_router
from .powerpoint import router as powerpoint_router
from .image import router as image_router
from .invoice import router as invoice_router
from .ai_extraction import router as ai_extraction_router

from backend.database import Base, engine, test_database_connection


app = FastAPI(
    title="AI Document Intelligence API",
    description="Document processing, extraction and validation API",
    version="1.0.0"
)


# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def home():
    return {
        "message": "AI Document Intelligence API is running",
        "status": "success"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "AI Document Intelligence"
    }


@app.get("/database-health")
def database_health():
    try:
        version = test_database_connection()

        return {
            "status": "success",
            "database": "connected",
            "version": version
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


# Register API Routers
app.include_router(document_router)
app.include_router(spreadsheet_router)
app.include_router(word_router)
app.include_router(powerpoint_router)
app.include_router(image_router)
app.include_router(invoice_router)
app.include_router(ai_extraction_router)


@app.on_event("startup")
def create_database_tables():
    Base.metadata.create_all(bind=engine)
