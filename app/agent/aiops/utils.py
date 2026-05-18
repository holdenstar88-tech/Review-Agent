"""Utility helpers for Review Agent workflow nodes."""

from typing import List


def format_tools_description(tools: List) -> str:
    """Format available LangChain/MCP tools for planning prompts."""

    descriptions = []
    for tool in tools:
        if hasattr(tool, "name") and hasattr(tool, "description"):
            descriptions.append(f"- {tool.name}: {tool.description}")
    return "\n".join(descriptions) or "暂无可用工具。"
