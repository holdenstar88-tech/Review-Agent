"""Web search MCP server for Review Agent.

Uses DuckDuckGo's instant-answer endpoint so the Agent can fetch lightweight
external context without requiring an API key.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List

import httpx
from fastmcp import FastMCP

logger = logging.getLogger("Web_Search_MCP_Server")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

mcp = FastMCP("WebSearch")


def _timeout() -> float:
    return float(os.getenv("WEB_SEARCH_TIMEOUT_SECONDS", "10"))


@mcp.tool()
def web_search(query: str, max_results: int = 5) -> Dict[str, Any]:
    """Search the web for current or external information."""

    if not query or not query.strip():
        raise ValueError("query cannot be empty")

    limit = max(1, min(max_results, 10))
    params = {
        "q": query,
        "format": "json",
        "no_html": "1",
        "skip_disambig": "1",
    }
    with httpx.Client(timeout=_timeout(), follow_redirects=True) as client:
        response = client.get("https://api.duckduckgo.com/", params=params)
        response.raise_for_status()
        payload = response.json()

    results: List[Dict[str, str]] = []
    abstract = payload.get("AbstractText")
    abstract_url = payload.get("AbstractURL")
    if abstract:
        results.append(
            {
                "title": payload.get("Heading") or query,
                "snippet": abstract,
                "url": abstract_url or "",
            }
        )

    for item in payload.get("RelatedTopics", []):
        if len(results) >= limit:
            break
        if "Topics" in item:
            nested_items = item.get("Topics", [])
        else:
            nested_items = [item]
        for nested in nested_items:
            if len(results) >= limit:
                break
            text = nested.get("Text")
            url = nested.get("FirstURL")
            if text:
                results.append({"title": text.split(" - ")[0][:120], "snippet": text, "url": url or ""})

    return {
        "query": query,
        "provider": "duckduckgo_instant_answer",
        "result_count": len(results),
        "results": results,
        "note": "DuckDuckGo instant answers may return sparse results for niche queries.",
    }


@mcp.tool()
def fetch_url_text(url: str, max_chars: int = 4000) -> Dict[str, Any]:
    """Fetch plain text from a URL for lightweight evidence collection."""

    if not url.startswith(("http://", "https://")):
        raise ValueError("Only http and https URLs are supported.")

    limit = max(500, min(max_chars, 12000))
    with httpx.Client(timeout=_timeout(), follow_redirects=True) as client:
        response = client.get(url, headers={"User-Agent": "ReviewAgent/1.0"})
        response.raise_for_status()
        text = response.text

    return {
        "url": str(response.url),
        "status_code": response.status_code,
        "content_type": response.headers.get("content-type", ""),
        "text": text[:limit],
        "truncated": len(text) > limit,
    }


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8006, path="/mcp")
