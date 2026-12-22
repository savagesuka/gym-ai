"""RAG/retrieval-модуль gym-ai (роль RAG)."""
from .config import RetrievalConfig
from .models import RetrievedDoc, SearchFilters

__all__ = ["RetrievalConfig", "RetrievedDoc", "SearchFilters"]
