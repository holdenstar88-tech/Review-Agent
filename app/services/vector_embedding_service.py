"""DashScope embedding service used by Milvus indexing and search."""

from __future__ import annotations

from typing import List

from langchain_core.embeddings import Embeddings
from loguru import logger
from openai import OpenAI

from app.config import config


class DashScopeEmbeddings(Embeddings):
    """LangChain-compatible DashScope embeddings client."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1",
        model: str = "text-embedding-v4",
        dimensions: int = 1024,
    ) -> None:
        if not api_key or api_key == "your-api-key-here":
            raise ValueError("Please configure DASHSCOPE_API_KEY or DASHSCOPE_EMBEDDING_API_KEY")

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        self.dimensions = dimensions

        masked_key = self._mask_api_key(api_key)
        logger.info(
            "DashScope embeddings initialized, model={}, dimensions={}, api_key={}",
            model,
            dimensions,
            masked_key,
        )

    @staticmethod
    def _mask_api_key(api_key: str) -> str:
        if len(api_key) > 8:
            return f"{api_key[:8]}...{api_key[-4:]}"
        return "***"

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []

        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=texts,
                dimensions=self.dimensions,
                encoding_format="float",
            )
            return [item.embedding for item in response.data]
        except Exception as exc:
            logger.error("Batch embedding failed: {}", exc)
            raise RuntimeError(f"Batch embedding failed: {exc}") from exc

    def embed_query(self, text: str) -> List[float]:
        if not text or not text.strip():
            raise ValueError("Query text cannot be empty")

        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=text,
                dimensions=self.dimensions,
                encoding_format="float",
            )
            return response.data[0].embedding
        except Exception as exc:
            logger.error("Query embedding failed: {}", exc)
            raise RuntimeError(f"Query embedding failed: {exc}") from exc


class LazyDashScopeEmbeddings(Embeddings):
    """Lazy wrapper that delays API key validation until the first request."""

    def __init__(self) -> None:
        self._client: DashScopeEmbeddings | None = None

    def _resolve(self) -> DashScopeEmbeddings:
        if self._client is None:
            api_key = config.dashscope_embedding_api_key or config.dashscope_api_key
            self._client = DashScopeEmbeddings(
                api_key=api_key,
                base_url=config.dashscope_embedding_api_base,
                model=config.dashscope_embedding_model,
                dimensions=1024,
            )
        return self._client

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._resolve().embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        return self._resolve().embed_query(text)


_vector_embedding_service: LazyDashScopeEmbeddings | None = None


def get_vector_embedding_service() -> LazyDashScopeEmbeddings:
    global _vector_embedding_service
    if _vector_embedding_service is None:
        _vector_embedding_service = LazyDashScopeEmbeddings()
    return _vector_embedding_service
