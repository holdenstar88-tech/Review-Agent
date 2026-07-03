"""MySQL-backed conversation history and session titles."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import pymysql
from loguru import logger

from app.config import config


DEFAULT_TITLE = "新对话"


class ConversationHistoryService:
    """Persist chat sessions and messages in MySQL."""

    def __init__(self) -> None:
        self._schema_ready = False
        self._available: Optional[bool] = None

    def ensure_schema(self) -> bool:
        if self._schema_ready:
            return True
        try:
            with self._connect(use_database=False) as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        f"CREATE DATABASE IF NOT EXISTS `{config.mysql_database}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                    )
                conn.commit()

            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS chat_sessions (
                            id VARCHAR(128) PRIMARY KEY,
                            title VARCHAR(255) NOT NULL DEFAULT '新对话',
                            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                                ON UPDATE CURRENT_TIMESTAMP
                        ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                        """
                    )
                    cursor.execute(
                        """
                        CREATE TABLE IF NOT EXISTS chat_messages (
                            id BIGINT AUTO_INCREMENT PRIMARY KEY,
                            session_id VARCHAR(128) NOT NULL,
                            role VARCHAR(32) NOT NULL,
                            content LONGTEXT NOT NULL,
                            metadata_json JSON NULL,
                            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            INDEX idx_session_created (session_id, created_at),
                            CONSTRAINT fk_chat_messages_session
                                FOREIGN KEY (session_id)
                                REFERENCES chat_sessions(id)
                                ON DELETE CASCADE
                        ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                        """
                    )
                conn.commit()
            self._schema_ready = True
            self._available = True
            return True
        except Exception as exc:
            self._available = False
            logger.warning("MySQL conversation history unavailable: {}", exc)
            return False

    def create_or_touch_session(self, session_id: str, title: str = DEFAULT_TITLE) -> None:
        if not self.ensure_schema():
            return
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO chat_sessions (id, title)
                        VALUES (%s, %s)
                        ON DUPLICATE KEY UPDATE updated_at = CURRENT_TIMESTAMP
                        """,
                        (session_id, title),
                    )
                conn.commit()
        except Exception as exc:
            logger.warning("Failed to create/touch chat session {}: {}", session_id, exc)

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not content or not self.ensure_schema():
            return
        self.create_or_touch_session(session_id)
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO chat_messages (session_id, role, content, metadata_json)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (
                            session_id,
                            role,
                            content,
                            json.dumps(metadata or {}, ensure_ascii=False),
                        ),
                    )
                    cursor.execute(
                        "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = %s",
                        (session_id,),
                    )
                conn.commit()
        except Exception as exc:
            logger.warning("Failed to add chat message for {}: {}", session_id, exc)

    def update_title(self, session_id: str, title: str) -> None:
        clean_title = self._clean_title(title)
        if not clean_title or not self.ensure_schema():
            return
        self.create_or_touch_session(session_id)
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE chat_sessions
                        SET title = %s, updated_at = CURRENT_TIMESTAMP
                        WHERE id = %s
                        """,
                        (clean_title, session_id),
                    )
                conn.commit()
        except Exception as exc:
            logger.warning("Failed to update chat session title {}: {}", session_id, exc)

    def should_generate_title(self, session_id: str) -> bool:
        session = self.get_session(session_id)
        return not session or session.get("title") in {"", DEFAULT_TITLE}

    def list_sessions(self, title_query: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        if not self.ensure_schema():
            return []
        limit = max(1, min(limit, 100))
        title_query = title_query.strip()
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    if title_query:
                        cursor.execute(
                            """
                            SELECT id, title, created_at, updated_at
                            FROM chat_sessions
                            WHERE title LIKE %s
                            ORDER BY updated_at DESC
                            LIMIT %s
                            """,
                            (f"%{title_query}%", limit),
                        )
                    else:
                        cursor.execute(
                            """
                            SELECT id, title, created_at, updated_at
                            FROM chat_sessions
                            ORDER BY updated_at DESC
                            LIMIT %s
                            """,
                            (limit,),
                        )
                    return [self._format_session(row) for row in cursor.fetchall()]
        except Exception as exc:
            logger.warning("Failed to list chat sessions: {}", exc)
            return []

    def get_messages(self, session_id: str) -> List[Dict[str, str]]:
        if not self.ensure_schema():
            return []
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT role, content, created_at
                        FROM chat_messages
                        WHERE session_id = %s
                        ORDER BY created_at ASC, id ASC
                        """,
                        (session_id,),
                    )
                    return [
                        {
                            "role": row["role"],
                            "content": row["content"],
                            "timestamp": self._format_datetime(row["created_at"]),
                        }
                        for row in cursor.fetchall()
                    ]
        except Exception as exc:
            logger.warning("Failed to load chat messages for {}: {}", session_id, exc)
            return []

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        if not self.ensure_schema():
            return None
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT id, title, created_at, updated_at
                        FROM chat_sessions
                        WHERE id = %s
                        """,
                        (session_id,),
                    )
                    row = cursor.fetchone()
                    return self._format_session(row) if row else None
        except Exception as exc:
            logger.warning("Failed to load chat session {}: {}", session_id, exc)
            return None

    def clear_session(self, session_id: str) -> bool:
        if not self.ensure_schema():
            return False
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("DELETE FROM chat_sessions WHERE id = %s", (session_id,))
                conn.commit()
            return True
        except Exception as exc:
            logger.warning("Failed to delete chat session {}: {}", session_id, exc)
            return False

    def is_available(self) -> bool:
        return self.ensure_schema() if self._available is not False else False

    def _connect(self, use_database: bool = True):
        kwargs = dict(
            host=config.mysql_host,
            port=config.mysql_port,
            user=config.mysql_user,
            password=config.mysql_password,
            charset=config.mysql_charset,
            connect_timeout=config.mysql_connect_timeout,
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
        if use_database:
            kwargs["database"] = config.mysql_database
        return pymysql.connect(**kwargs)

    def _clean_title(self, title: str) -> str:
        clean = " ".join(str(title or "").replace("\n", " ").split())
        clean = clean.strip("「」\"'`：:，,。.")
        return clean[:40] or DEFAULT_TITLE

    def _format_session(self, row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "title": row.get("title") or DEFAULT_TITLE,
            "created_at": self._format_datetime(row.get("created_at")),
            "updated_at": self._format_datetime(row.get("updated_at")),
        }

    def _format_datetime(self, value: Any) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value) if value else ""


conversation_history_service = ConversationHistoryService()
