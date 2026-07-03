"""MySQL MCP server for Review Agent.

The tools are intentionally read-only by default. They let the Agent inspect
schemas and run bounded SELECT-style queries when MCP is enabled.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional

from fastmcp import FastMCP

logger = logging.getLogger("MySQL_MCP_Server")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

mcp = FastMCP("MySQL")

READ_ONLY_SQL = re.compile(r"^\s*(select|show|describe|desc|explain)\b", re.IGNORECASE)
BLOCKED_SQL = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create|replace|grant|revoke|load|call)\b",
    re.IGNORECASE,
)


def _settings() -> Dict[str, Any]:
    return {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DATABASE", "review_agent"),
        "connect_timeout": int(os.getenv("MYSQL_QUERY_TIMEOUT_SECONDS", "10")),
        "read_timeout": int(os.getenv("MYSQL_QUERY_TIMEOUT_SECONDS", "10")),
        "write_timeout": int(os.getenv("MYSQL_QUERY_TIMEOUT_SECONDS", "10")),
        "charset": "utf8mb4",
        "cursorclass": None,
    }


def _connect():
    try:
        import pymysql
        from pymysql.cursors import DictCursor
    except ImportError as exc:
        raise RuntimeError("pymysql is required. Install project dependencies before starting mysql_server.py") from exc

    settings = _settings()
    settings["cursorclass"] = DictCursor
    return pymysql.connect(**settings)


def _validate_read_only(sql: str) -> None:
    statements = [part.strip() for part in sql.split(";") if part.strip()]
    if len(statements) != 1:
        raise ValueError("Only one SQL statement is allowed per tool call.")
    if not READ_ONLY_SQL.search(sql) or BLOCKED_SQL.search(sql):
        raise ValueError("Only read-only SELECT/SHOW/DESCRIBE/EXPLAIN statements are allowed.")


@mcp.tool()
def mysql_health_check() -> Dict[str, Any]:
    """Check whether the configured MySQL database is reachable."""

    try:
        with _connect() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1 AS ok")
                row = cursor.fetchone()
        return {"status": "connected", "database": _settings()["database"], "result": row}
    except Exception as exc:
        logger.warning("MySQL health check failed: %s", exc)
        return {"status": "error", "database": _settings()["database"], "message": str(exc)}


@mcp.tool()
def list_mysql_tables() -> Dict[str, Any]:
    """List tables in the configured MySQL database."""

    with _connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SHOW TABLES")
            rows = cursor.fetchall()
    table_key = f"Tables_in_{_settings()['database']}"
    tables = [row.get(table_key) or next(iter(row.values())) for row in rows]
    return {"database": _settings()["database"], "tables": tables}


@mcp.tool()
def describe_mysql_table(table_name: str) -> Dict[str, Any]:
    """Describe columns for one MySQL table."""

    if not re.match(r"^[A-Za-z0-9_]+$", table_name):
        raise ValueError("Invalid table name.")
    with _connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(f"DESCRIBE `{table_name}`")
            columns = cursor.fetchall()
    return {"database": _settings()["database"], "table": table_name, "columns": columns}


@mcp.tool()
def query_mysql(sql: str, limit: int = 50) -> Dict[str, Any]:
    """Run a bounded read-only MySQL query."""

    _validate_read_only(sql)
    safe_limit = max(1, min(limit, 200))
    bounded_sql = sql.strip().rstrip(";")
    if re.search(r"\blimit\b", bounded_sql, re.IGNORECASE) is None and bounded_sql.lower().startswith("select"):
        bounded_sql = f"{bounded_sql} LIMIT {safe_limit}"

    with _connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(bounded_sql)
            rows: List[Dict[str, Any]] = cursor.fetchall()

    return {
        "database": _settings()["database"],
        "sql": bounded_sql,
        "row_count": len(rows),
        "rows": rows,
    }


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8005, path="/mcp")
