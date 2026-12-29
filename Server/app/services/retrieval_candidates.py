"""Vector candidate collection shared by the RAG and strict ranking policies."""
import logging
import math
from dataclasses import dataclass
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from app.ingestion.source_locations import enrich_citation_metadata

logger = logging.getLogger(__name__)


class RetrievalUnavailable(RuntimeError):
    """A dependency failed before the search could establish whether matches exist."""


_init_lock = Lock()


def retrieval_clients(get_embedding_service, get_vector_db_client):
    """Keep concurrent cold starts from initializing competing singleton stores."""
    try:
        with _init_lock:
            encoder = get_embedding_service()
            return encoder, get_vector_db_client(embedding_dim=encoder.get_dimension())
    except Exception as exc:
        raise RetrievalUnavailable("Cannot initialize retrieval services") from exc


@dataclass
class RetrievedChunk:
    """Retrieved chunk with metadata."""
    chunk_id: str
    document_id: str
    text: str
    similarity: float
    chunk_index: int
    source_type: str
    metadata: Dict[str, Any]
    document_title: str = ""
    token_count: int = 0
    context_before: Optional[str] = None
    context_after: Optional[str] = None


def fetch_candidates(
    embedding_service, vector_db, *, variants: List[str], workspace_id: str, collection_name: str,
    top_k: int, score_threshold: float, resolve_version: bool = False,
) -> Tuple[List[RetrievedChunk], int]:
    """One vector read path for expanded RAG and exact-query top-k requests.

    The worker writes the workspace collection. Only the version-aware
    top-k API opts into resolving a dimension-specific collection.
    """
    candidates: Dict[str, RetrievedChunk] = {}
    dimension = 0
    for rank, variant in enumerate(variants):
        try:
            vector = embedding_service.embed_query(variant)
            expected = embedding_service.get_dimension()
            if vector is None or len(vector) == 0 or len(vector) != expected:
                raise RetrievalUnavailable(f"Query embedding dimension mismatch, expected {expected}D")
            if not all(math.isfinite(value) for value in vector):
                raise RetrievalUnavailable("Non-finite query embedding")
            dimension = len(vector)
            collection = (
                vector_db.resolve_collection_name(collection_name, embedding_dim=dimension)
                if resolve_version else collection_name
            )
            hits = vector_db.search_similar(
                collection_name=collection, query_vector=vector, workspace_id=workspace_id,
                limit=max(top_k * 3, 12), score_threshold=score_threshold,
            )
        except RetrievalUnavailable:
            raise
        except Exception as exc:
            raise RetrievalUnavailable("Vector retrieval unavailable") from exc
        for hit in hits:
            try:
                chunk = _read_candidate(hit, workspace_id, collection, variant, rank)
            except (TypeError, ValueError, AttributeError, OverflowError):
                logger.warning("Ignoring malformed vector hit", exc_info=True)
                continue
            if chunk is None:
                continue
            old = candidates.get(chunk.chunk_id)
            if old is None or chunk.similarity > old.similarity:
                candidates[chunk.chunk_id] = chunk
    return list(candidates.values()), dimension


def _read_candidate(hit, workspace_id, collection, variant, rank) -> Optional[RetrievedChunk]:
    payload = hit.get("payload") or {}
    if not payload.get("workspace_id") or str(payload["workspace_id"]) != workspace_id:
        return None
    chunk_id = str(payload.get("chunk_id") or "").strip()
    document_id = str(payload.get("document_id") or "").strip()
    similarity = float(hit.get("similarity", 0))
    if not chunk_id or not document_id or not math.isfinite(similarity) or not 0 <= similarity <= 1.000001:
        return None
    similarity = min(1.0, similarity)  # cosine roundoff for an exact match
    title = str(payload.get("document_title") or "")
    source = str(payload.get("source_type") or "unknown")
    index = int(payload.get("chunk_index") or 0)
    count = int(payload.get("token_count") or 0)
    text = payload.get("text") or payload.get("chunk_text") or payload.get("text_preview") or ""
    if not isinstance(text, str) or count < 0 or index < 0:
        return None
    metadata = enrich_citation_metadata(
        payload.get("metadata") or {}, document_title=title, source_type=source,
    )
    metadata.update(
        chunk_id=chunk_id, document_id=document_id, chunk_index=index,
        document_title=title, best_variant=variant, variant_rank=rank,
        retrieval_collection=collection, vector_similarity=round(similarity, 4),
    )
    return RetrievedChunk(
        chunk_id=chunk_id, document_id=document_id, similarity=similarity,
        text=text,
        chunk_index=index, source_type=source, document_title=title, metadata=metadata,
        token_count=count,
        context_before=payload.get("context_before"), context_after=payload.get("context_after"),
    )
