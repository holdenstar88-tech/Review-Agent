"""Milvus similarity search service."""

from __future__ import annotations

from typing import Any, Dict, List

from langchain_core.documents import Document
from loguru import logger
from pymilvus import Collection

from app.core.milvus_client import milvus_manager
from app.services.vector_embedding_service import get_vector_embedding_service


class SearchResult:
    """Search result item."""

    def __init__(self, id: str, content: str, score: float, metadata: Dict[str, Any]):
        self.id = id
        self.content = content
        self.score = score
        self.metadata = metadata

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "score": self.score,
            "metadata": self.metadata,
        }


class VectorSearchService:
    """Search similar documents from Milvus."""

    def __init__(self) -> None:
        self.collection: Collection | None = None
        logger.info("Vector search service initialized")

    def _ensure_collection(self) -> Collection:
        if self.collection is not None:
            return self.collection
        milvus_manager.connect()
        self.collection = milvus_manager.get_collection()
        return self.collection

    def search_similar_documents(self, query: str, top_k: int = 3) -> List[SearchResult]:
        if not query or not query.strip():
            raise ValueError("Query text cannot be empty")
        if top_k <= 0:
            raise ValueError("top_k must be greater than 0")

        try:
            logger.info("Searching similar documents, query={}, topK={}", query, top_k)

            query_vector = get_vector_embedding_service().embed_query(query)
            logger.debug("Query embedding generated, dimension={}", len(query_vector))

            collection = self._ensure_collection()

            search_params = {
                "metric_type": "L2",
                "params": {"nprobe": 10},
            }

            results = collection.search(
                data=[query_vector],
                anns_field="vector",
                param=search_params,
                limit=top_k,
                output_fields=["id", "content", "metadata"],
            )

            search_results: List[SearchResult] = []
            for hits in results:
                for hit in hits:
                    search_results.append(
                        SearchResult(
                            id=hit.entity.get("id"),
                            content=hit.entity.get("content"),
                            score=hit.distance,
                            metadata=hit.entity.get("metadata", {}),
                        )
                    )

            logger.info("Search complete, found {} documents", len(search_results))
            return search_results
        except Exception as exc:
            logger.error("Search failed: {}", exc)
            raise RuntimeError(f"Search failed: {exc}") from exc


vector_search_service = VectorSearchService()
