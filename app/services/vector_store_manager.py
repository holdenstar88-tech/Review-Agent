"""Milvus vector store wrapper for document insert, delete and similarity search."""

from __future__ import annotations

import time
import uuid
from typing import List

from langchain_core.documents import Document
from langchain_milvus import Milvus
from loguru import logger

from app.config import config
from app.core.milvus_client import milvus_manager
from app.services.vector_embedding_service import get_vector_embedding_service


COLLECTION_NAME = "biz"


class VectorStoreManager:
    """Encapsulates LangChain Milvus VectorStore operations."""

    def __init__(self) -> None:
        self.collection_name = COLLECTION_NAME
        self.vector_store: Milvus | None = None

    def _ensure_vector_store(self) -> Milvus:
        if self.vector_store is not None:
            return self.vector_store

        try:
            milvus_manager.connect()

            connection_args = {
                "host": config.milvus_host,
                "port": str(config.milvus_port),
            }

            vector_store = Milvus(
                embedding_function=get_vector_embedding_service(),
                collection_name=self.collection_name,
                connection_args=connection_args,
                auto_id=False,
                drop_old=False,
                text_field="content",
                vector_field="vector",
                primary_field="id",
                metadata_field="metadata",
            )
            self.vector_store = vector_store

            logger.info(
                "VectorStore initialized successfully on {}:{}, collection={}",
                config.milvus_host,
                config.milvus_port,
                self.collection_name,
            )
            return vector_store
        except Exception as exc:
            logger.error("VectorStore initialization failed: {}", exc)
            raise

    def add_documents(self, documents: List[Document]) -> List[str]:
        if not documents:
            return []

        vector_store = self._ensure_vector_store()

        try:
            start_time = time.time()
            ids = [str(uuid.uuid4()) for _ in documents]
            result_ids = vector_store.add_documents(documents, ids=ids)
            try:
                milvus_manager.get_collection().flush()
            except Exception:
                pass
            elapsed = time.time() - start_time
            logger.info(
                "Added {} documents to VectorStore in {:.2f}s, avg {:.2f}s/doc",
                len(documents),
                elapsed,
                elapsed / len(documents),
            )
            return result_ids
        except Exception as exc:
            logger.error("Failed to add documents: {}", exc)
            raise

    def delete_by_source(self, file_path: str) -> int:
        try:
            milvus_manager.connect()
            collection = milvus_manager.get_collection()
            normalized_path = file_path.replace('"', '\\"')
            expr = f'metadata["_source"] == "{normalized_path}"'

            result = collection.delete(expr)
            try:
                collection.flush()
            except Exception:
                pass
            deleted_count = result.delete_count if hasattr(result, "delete_count") else 0
            logger.info("Deleted {} documents for source={}", deleted_count, file_path)
            return deleted_count
        except Exception as exc:
            logger.warning("Failed to delete old documents for {}: {}", file_path, exc)
            return 0

    def get_vector_store(self) -> Milvus:
        return self._ensure_vector_store()

    def similarity_search(self, query: str, k: int = 3) -> List[Document]:
        vector_store = self._ensure_vector_store()

        try:
            docs = vector_store.similarity_search(query, k=k)
            logger.debug("Similarity search done, query='{}', hits={}", query, len(docs))
            return docs
        except Exception as exc:
            logger.error("Similarity search failed: {}", exc)
            return []


vector_store_manager = VectorStoreManager()
