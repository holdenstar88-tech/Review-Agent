"""Markdown-backed entity memory for stable user preferences."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List

from loguru import logger


SECTION_TITLES = [
    "语言偏好",
    "技术栈偏好",
    "开发风格",
    "使用习惯",
    "明确不喜欢",
    "最近观察",
]


class EntityMemoryService:
    """Persist stable user preferences in a small Markdown profile."""

    def __init__(self, memory_path: str = "data/entity_memory/user_profile.md") -> None:
        self.memory_path = Path(memory_path)

    def read_context(self) -> str:
        self._ensure_file()
        content = self.memory_path.read_text(encoding="utf-8").strip()
        return content

    def build_context_block(self) -> str:
        content = self.read_context()
        return (
            "以下是用户长期偏好与习惯记忆。它只描述用户偏好，不是外部知识库事实；"
            "回答时优先遵守这些偏好，但不要编造没有记录的信息。\n\n"
            f"{content}"
        )

    def update_from_conversation(self, user_text: str, assistant_text: str = "") -> List[str]:
        """Extract stable preferences from a conversation and append new memories."""

        candidates = self._extract_candidates(user_text, assistant_text)
        if not candidates:
            return []

        self._ensure_file()
        sections = self._parse_sections(self.memory_path.read_text(encoding="utf-8"))
        added: List[str] = []

        for section, items in candidates.items():
            existing = sections.setdefault(section, [])
            existing_norm = {self._normalize_item(item) for item in existing}
            for item in items:
                item = item.strip()
                if not item:
                    continue
                normalized = self._normalize_item(item)
                if normalized in existing_norm:
                    continue
                existing.append(item)
                existing_norm.add(normalized)
                added.append(f"{section}: {item}")

        if added:
            self.memory_path.write_text(self._render_sections(sections), encoding="utf-8")
            logger.info("Entity memory updated, added {} items", len(added))

        return added

    def _ensure_file(self) -> None:
        self.memory_path.parent.mkdir(parents=True, exist_ok=True)
        if self.memory_path.exists():
            return

        sections = {title: [] for title in SECTION_TITLES}
        sections["最近观察"].append(f"{datetime.now().date().isoformat()} 初始化用户实体记忆。")
        self.memory_path.write_text(self._render_sections(sections), encoding="utf-8")

    def _extract_candidates(self, user_text: str, assistant_text: str = "") -> Dict[str, List[str]]:
        text = user_text.strip()
        if not text:
            return {}

        candidates: Dict[str, List[str]] = {title: [] for title in SECTION_TITLES}
        lowered = text.lower()

        if re.search(r"(以后|之后|后续|默认|始终|一直|请用|用中文|中文回答|英文回答|english|chinese)", text, re.I):
            if re.search(r"(中文|汉语|chinese)", text, re.I):
                candidates["语言偏好"].append("默认使用中文回答。")
            if re.search(r"(英文|英语|english)", text, re.I):
                candidates["语言偏好"].append("用户可能偏好英文回答。")

        tech_hits = self._find_tech_preferences(text)
        if tech_hits:
            candidates["技术栈偏好"].append(f"常用或偏好的技术栈：{', '.join(tech_hits)}。")

        style_patterns = [
            (r"(简洁|直接|少废话|不要啰嗦)", "偏好简洁直接的回答风格。"),
            (r"(详细|展开|完整|一步步|逐步)", "偏好步骤清晰、解释充分的回答。"),
            (r"(先给结论|结论先行)", "偏好结论先行。"),
            (r"(代码|实现|直接改|落地)", "偏好可落地的工程实现建议。"),
        ]
        for pattern, memory in style_patterns:
            if re.search(pattern, text, re.I):
                candidates["开发风格"].append(memory)

        habit_patterns = [
            (r"(windows|powershell|docker desktop)", "常在 Windows / PowerShell / Docker Desktop 环境下开发和测试。"),
            (r"(fastapi|langgraph|langchain|milvus|mcp)", "关注 Agent、RAG、工具调用和后端工程化能力。"),
            (r"(简历|hr|面试)", "近期关注简历优化、面试表达和项目量化指标。"),
        ]
        for pattern, memory in habit_patterns:
            if re.search(pattern, lowered, re.I):
                candidates["使用习惯"].append(memory)

        dislike_patterns = [
            (r"(不要|不喜欢|避免).*(编造|瞎编|虚构)", "不喜欢编造信息，要求明确区分事实、推断和未验证内容。"),
            (r"(不要|不喜欢|避免).*(太长|啰嗦)", "不喜欢过度冗长的回答。"),
        ]
        for pattern, memory in dislike_patterns:
            if re.search(pattern, text, re.I):
                candidates["明确不喜欢"].append(memory)

        if len(text) <= 240 and any(candidates[section] for section in SECTION_TITLES[:-1]):
            candidates["最近观察"].append(f"{datetime.now().date().isoformat()} 用户表达了可长期复用的偏好。")

        return {section: items for section, items in candidates.items() if items}

    def _find_tech_preferences(self, text: str) -> List[str]:
        known_terms = [
            "FastAPI",
            "LangGraph",
            "LangChain",
            "Milvus",
            "MySQL",
            "Docker",
            "PowerShell",
            "MCP",
            "RAG",
            "Python",
            "Vue",
            "React",
        ]
        hits = []
        for term in known_terms:
            if re.search(rf"\b{re.escape(term)}\b", text, re.I):
                hits.append(term)
        return hits

    def _parse_sections(self, content: str) -> Dict[str, List[str]]:
        sections = {title: [] for title in SECTION_TITLES}
        current: str | None = None
        for raw_line in content.splitlines():
            line = raw_line.strip()
            heading = re.match(r"^##\s+(.+)$", line)
            if heading:
                title = heading.group(1).strip()
                current = title if title in sections else None
                continue
            if current and line.startswith("- "):
                sections[current].append(line[2:].strip())
        return sections

    def _render_sections(self, sections: Dict[str, Iterable[str]]) -> str:
        parts = ["# 用户实体记忆", ""]
        for title in SECTION_TITLES:
            parts.append(f"## {title}")
            items = list(sections.get(title, []))
            if items:
                parts.extend(f"- {item}" for item in items)
            else:
                parts.append("- 暂无稳定记录。")
            parts.append("")
        return "\n".join(parts).rstrip() + "\n"

    def _normalize_item(self, item: str) -> str:
        return re.sub(r"\s+", "", item.strip().lower().rstrip("。.;；"))


entity_memory_service = EntityMemoryService()
