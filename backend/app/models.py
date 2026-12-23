
import uuid

from sqlalchemy import (
    Column,
    String,
    Text,
    DateTime,
    JSON,
    Index,
    ForeignKey
)
from sqlalchemy.sql import func

from backend.database import Base


# 1. Documents
class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="queued", index=True)
    extracted_data = Column(JSON, nullable=True)
    corrections = Column(JSON, nullable=False, default=dict)
    error_message = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    def __repr__(self):
        return f"<Document id={self.id} filename={self.filename} status={self.status}>"


# 2. Validation Errors
class ValidationError(Base):
    __tablename__ = "validation_errors"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    field_name = Column(String(255), nullable=True)
    error_type = Column(String(100), nullable=False)
    message = Column(Text, nullable=False)
    expected_value = Column(Text, nullable=True)
    actual_value = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )


# 3. Processing History
class ProcessingHistory(Base):
    __tablename__ = "processing_history"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    action = Column(String(100), nullable=False)
    status = Column(String(30), nullable=False)
    message = Column(Text, nullable=True)
    details = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )


# 4. Invoice Registry
class InvoiceRegistry(Base):
    __tablename__ = "invoice_registry"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    invoice_key = Column(
        String(512),
        nullable=False,
        unique=True,
        index=True
    )

    invoice_number = Column(String(255), nullable=False)
    supplier_name = Column(String(255), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )


# 5. Document Embeddings - Semantic Search
class DocumentEmbedding(Base):
    __tablename__ = "document_embeddings"

    id = Column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True
    )

    content = Column(Text, nullable=False)
    embedding = Column(JSON, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )


# Database indexes
Index("idx_documents_created_at", Document.created_at)
Index("idx_validation_errors_created_at", ValidationError.created_at)
Index("idx_processing_history_created_at", ProcessingHistory.created_at)
