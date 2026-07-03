"""Directory indexing service for Milvus-backed knowledge base."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from loguru import logger

from app.services.document_splitter_service import document_splitter_service
from app.services.vector_store_manager import vector_store_manager


class IndexingResult:
    """Indexing run result."""

    def __init__(self) -> None:
        self.success = False
        self.directory_path = ""
        self.total_files = 0
        self.success_count = 0
        self.fail_count = 0
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.error_message = ""
        self.failed_files: Dict[str, str] = {}

    def increment_success_count(self) -> None:
        self.success_count += 1

    def increment_fail_count(self) -> None:
        self.fail_count += 1

    def add_failed_file(self, file_path: str, error: str) -> None:
        self.failed_files[file_path] = error

    def get_duration_ms(self) -> int:
        if self.start_time and self.end_time:
            return int((self.end_time - self.start_time).total_seconds() * 1000)
        return 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "directory_path": self.directory_path,
            "total_files": self.total_files,
            "success_count": self.success_count,
            "fail_count": self.fail_count,
            "duration_ms": self.get_duration_ms(),
            "error_message": self.error_message,
            "failed_files": self.failed_files,
        }


class VectorIndexService:
    """Read files, split them into chunks and write them into Milvus."""

    def __init__(self) -> None:
        self.upload_path = "./uploads"
        logger.info("Vector indexing service initialized")

    def index_directory(self, directory_path: Optional[str] = None) -> IndexingResult:
        result = IndexingResult()
        result.start_time = datetime.now()

        try:
            target_path = directory_path if directory_path else self.upload_path
            dir_path = Path(target_path).resolve()

            if not dir_path.exists() or not dir_path.is_dir():
                raise ValueError(f"Directory does not exist or is invalid: {target_path}")

            result.directory_path = str(dir_path)

            files = list(dir_path.glob("*.txt")) + list(dir_path.glob("*.md"))
            if not files:
                logger.warning("No supported files found in directory: {}", target_path)
                result.end_time = datetime.now()
                result.success = True
                return result

            result.total_files = len(files)
            logger.info("Indexing directory {}, files found={}", target_path, len(files))

            for file_path in files:
                try:
                    self.index_single_file(str(file_path))
                    result.increment_success_count()
                    logger.info("Indexed file successfully: {}", file_path.name)
                except Exception as exc:
                    result.increment_fail_count()
                    result.add_failed_file(str(file_path), str(exc))
                    logger.error("Failed to index file {}: {}", file_path.name, exc)

            result.success = result.fail_count == 0
            result.end_time = datetime.now()
            logger.info(
                "Directory indexing complete, total={}, success={}, failed={}",
                result.total_files,
                result.success_count,
                result.fail_count,
            )
            return result
        except Exception as exc:
            logger.error("Directory indexing failed: {}", exc)
            result.success = False
            result.error_message = str(exc)
            result.end_time = datetime.now()
            return result

    def index_single_file(self, file_path: str) -> None:
        path = Path(file_path).resolve()
        if not path.exists() or not path.is_file():
            raise ValueError(f"File does not exist: {file_path}")

        logger.info("Indexing file: {}", path)

        try:
            content = path.read_text(encoding="utf-8")
            logger.info("Read file {}, content length={}", path, len(content))

            normalized_path = path.as_posix()
            vector_store_manager.delete_by_source(normalized_path)

            documents = document_splitter_service.split_document(content, normalized_path)
            logger.info("Document split complete: {} -> {} chunks", file_path, len(documents))

            if documents:
                vector_store_manager.add_documents(documents)
                logger.info("File indexed successfully: {}, chunks={}", file_path, len(documents))
            else:
                logger.warning("File content is empty or cannot be split: {}", file_path)
        except Exception as exc:
            logger.error("Failed to index file {}: {}", file_path, exc)
            raise RuntimeError(f"Failed to index file: {exc}") from exc


vector_index_service = VectorIndexService()

