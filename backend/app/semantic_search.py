
from sentence_transformers import SentenceTransformer

# Local embedding model
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

_model = None


def get_embedding_model():
    global _model

    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)

    return _model


def generate_embedding(text: str) -> list[float]:
    if not text or not text.strip():
        raise ValueError("Text cannot be empty.")

    model = get_embedding_model()

    embedding = model.encode(
        text,
        normalize_embeddings=True
    )

    return embedding.tolist()


def calculate_similarity(
    query_embedding: list[float],
    document_embedding: list[float]
) -> float:

    if len(query_embedding) != len(document_embedding):
        raise ValueError("Embedding dimensions do not match.")

    return sum(
        a * b
        for a, b in zip(query_embedding, document_embedding)
    )
