"""Application configuration."""

from typing import Any, Dict

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Review Agent"
    app_version: str = "1.0.0"
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 9900

    dashscope_api_key: str = ""
    dashscope_api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_model: str = "qwen-max"
    dashscope_embedding_api_key: str = ""
    dashscope_embedding_api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_embedding_model: str = "text-embedding-v4"
    review_model: str = "deepseek-chat"

    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_timeout: int = 10000

    rag_top_k: int = 3
    rag_model: str = "qwen-max"
    enable_mcp: bool = False

    chunk_max_size: int = 800
    chunk_overlap: int = 100

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "review_agent"
    mysql_charset: str = "utf8mb4"
    mysql_connect_timeout: int = 5

    mcp_cls_transport: str = "streamable-http"
    mcp_cls_url: str = "http://localhost:8003/mcp"
    mcp_monitor_transport: str = "streamable-http"
    mcp_monitor_url: str = "http://localhost:8004/mcp"
    mcp_mysql_transport: str = "streamable-http"
    mcp_mysql_url: str = "http://localhost:8005/mcp"
    mcp_search_transport: str = "streamable-http"
    mcp_search_url: str = "http://localhost:8006/mcp"

    @property
    def mcp_servers(self) -> Dict[str, Dict[str, Any]]:
        return {
            "cls": {
                "transport": self.mcp_cls_transport,
                "url": self.mcp_cls_url,
            },
            "monitor": {
                "transport": self.mcp_monitor_transport,
                "url": self.mcp_monitor_url,
            },
            "mysql": {
                "transport": self.mcp_mysql_transport,
                "url": self.mcp_mysql_url,
            },
            "search": {
                "transport": self.mcp_search_transport,
                "url": self.mcp_search_url,
            },
        }


config = Settings()
