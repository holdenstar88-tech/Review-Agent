"""Review Agent monitoring MCP server.

This server returns deterministic mock data for learning-oriented problem
analysis, technical troubleshooting, and MCP tool integration demos.
"""

from __future__ import annotations

import logging
import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastmcp import FastMCP

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("Monitor_MCP_Server")

mcp = FastMCP("Monitor")


def _parse_time(time_str: Optional[str], offset_hours: int = 0) -> datetime:
    if time_str:
        try:
            return datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            logger.warning("Invalid time format: %s", time_str)
    return datetime.now() + timedelta(hours=offset_hours)


def _series(start: datetime, end: datetime, interval_minutes: int, base: float, step: float) -> List[Dict[str, Any]]:
    points: List[Dict[str, Any]] = []
    current = start
    index = 0
    while current <= end:
        value = max(0.0, min(100.0, base + index * step + random.uniform(-2.0, 2.0)))
        points.append({"timestamp": current.strftime("%H:%M"), "value": round(value, 1)})
        current += timedelta(minutes=interval_minutes)
        index += 1
    return points


@mcp.tool()
def query_cpu_metrics(
    service_name: str,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    interval: str = "1m",
) -> Dict[str, Any]:
    """Query mock CPU metrics for a service."""

    start = _parse_time(start_time, -1)
    end = _parse_time(end_time, 0)
    interval_minutes = 5 if interval == "5m" else 1
    points = _series(start, end, interval_minutes, base=35.0, step=3.2)
    values = [point["value"] for point in points]
    high_usage = bool(values and max(values) > 80.0)
    return {
        "service_name": service_name,
        "metric_name": "cpu_usage_percent",
        "interval": interval,
        "data_points": points,
        "statistics": {
            "avg": round(sum(values) / len(values), 2) if values else 0,
            "max": max(values) if values else 0,
            "min": min(values) if values else 0,
        },
        "analysis": "CPU usage is high; check hot loops, slow queries, and concurrent tasks."
        if high_usage
        else "CPU usage is within the normal mock range.",
    }


@mcp.tool()
def query_memory_metrics(
    service_name: str,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    interval: str = "1m",
) -> Dict[str, Any]:
    """Query mock memory metrics for a service."""

    start = _parse_time(start_time, -1)
    end = _parse_time(end_time, 0)
    interval_minutes = 5 if interval == "5m" else 1
    points = _series(start, end, interval_minutes, base=42.0, step=2.4)
    values = [point["value"] for point in points]
    pressure = bool(values and max(values) > 75.0)
    return {
        "service_name": service_name,
        "metric_name": "memory_usage_percent",
        "interval": interval,
        "data_points": points,
        "statistics": {
            "avg": round(sum(values) / len(values), 2) if values else 0,
            "max": max(values) if values else 0,
            "min": min(values) if values else 0,
        },
        "analysis": "Memory pressure is visible; inspect caches, object retention, and batch size."
        if pressure
        else "Memory usage is within the normal mock range.",
    }


@mcp.tool()
def query_process_list(service_name: str = "review-agent") -> Dict[str, Any]:
    """Return mock process information."""

    return {
        "service_name": service_name,
        "processes": [
            {"pid": 1024, "name": "uvicorn", "cpu": 12.5, "memory_mb": 420},
            {"pid": 2048, "name": "worker", "cpu": 8.2, "memory_mb": 256},
        ],
    }


@mcp.tool()
def search_historical_tickets(
    service_name: Optional[str] = None,
    issue_type: Optional[str] = None,
    limit: int = 5,
) -> Dict[str, Any]:
    """Return mock historical troubleshooting records."""

    records = [
        {
            "title": "RAG recall was low because chunk size was too small",
            "issue_type": "rag",
            "summary": "Increased chunk size and overlap, then tuned TopK.",
        },
        {
            "title": "SSE stream rendered duplicate final content",
            "issue_type": "frontend",
            "summary": "Deduplicated final report handling on complete events.",
        },
        {
            "title": "Tool result not used by final answer",
            "issue_type": "agent",
            "summary": "Added execution history to replanner response prompt.",
        },
    ]
    if issue_type:
        records = [record for record in records if record["issue_type"] == issue_type]
    return {
        "service_name": service_name or "review-agent",
        "issue_type": issue_type,
        "records": records[: max(1, limit)],
    }


@mcp.tool()
def get_service_info(service_name: str = "review-agent") -> Dict[str, Any]:
    """Return mock service metadata."""

    return {
        "service_name": service_name,
        "description": "Review Agent personal learning problem-solving system",
        "capabilities": ["knowledge retrieval", "chat agent", "plan-execute-replan workflow"],
        "status": "mock-running",
    }


@mcp.tool()
def list_all_services() -> Dict[str, Any]:
    """List mock services exposed to the Review Agent."""

    return {
        "services": [
            {"name": "review-agent", "status": "running"},
            {"name": "milvus", "status": "running"},
            {"name": "mcp-cls", "status": "running"},
            {"name": "mcp-monitor", "status": "running"},
        ]
    }


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8004, path="/mcp")
