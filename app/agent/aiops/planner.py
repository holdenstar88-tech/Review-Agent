"""Planner node for the Review Agent workflow."""

from textwrap import dedent
from typing import Any, Dict, List

from langchain_core.prompts import ChatPromptTemplate
from langchain_qwq import ChatQwen
from loguru import logger
from pydantic import BaseModel, Field

from app.config import config
from app.tools import get_current_time, retrieve_knowledge

from .state import PlanExecuteState
from .utils import format_tools_description


class Plan(BaseModel):
    """Structured plan output."""

    steps: List[str] = Field(
        description="Ordered, actionable steps for solving the user's learning or technical problem."
    )


planner_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            dedent(
                """
                你是 Review Agent 的规划节点，负责把用户的学习或技术问题拆成可执行步骤。

                可用工具：
                {tools_description}

                已检索到的相关知识库资料：
                {experience_context}

                规划要求：
                - 先理解问题，再检索知识，最后形成可执行解决路径。
                - 步骤数量保持在 3 到 6 步，避免空泛和重复。
                - 每个步骤必须说明要获取什么信息、使用什么工具或完成什么分析。
                - 如果知识库资料相关，优先把它纳入解决路径。
                - 如果资料不足，计划中要包含“明确缺失信息并给出补充方向”。
                - 这是个人学习问题解决系统，不要把任务规划成运维告警诊断。
                """
            ).strip(),
        ),
        ("placeholder", "{messages}"),
    ]
)


async def planner(state: PlanExecuteState) -> Dict[str, Any]:
    """Create an execution plan for the Review Agent workflow."""

    logger.info("=== Review Planner: creating solution plan ===")
    input_text = state.get("input", "")

    try:
        experience_docs = ""
        try:
            context = await retrieve_knowledge.ainvoke({"query": input_text})
            if context and str(context).strip():
                experience_docs = str(context)
                logger.info(f"Knowledge context found, length={len(experience_docs)}")
        except Exception as exc:
            logger.warning("Knowledge retrieval during planning failed: {}", exc)

        local_tools = [get_current_time, retrieve_knowledge]
        mcp_tools = []
        if config.enable_mcp:
            try:
                from app.agent.mcp_client import get_mcp_client_with_retry

                mcp_client = await get_mcp_client_with_retry()
                mcp_tools = await mcp_client.get_tools()
            except Exception as exc:
                logger.warning("Skipping MCP tools during planning: {}", exc)
        all_tools = local_tools + mcp_tools
        tools_description = format_tools_description(all_tools)

        experience_context = experience_docs or "未检索到直接相关资料。"

        llm = ChatQwen(
            model=config.review_model,
            api_key=config.dashscope_api_key,
            base_url=config.dashscope_api_base,
            temperature=0,
        )
        planner_chain = planner_prompt | llm.with_structured_output(Plan)

        plan_result = await planner_chain.ainvoke(
            {
                "messages": [("user", input_text)],
                "tools_description": tools_description,
                "experience_context": experience_context,
            }
        )

        if isinstance(plan_result, Plan):
            plan_steps = plan_result.steps
        else:
            plan_steps = plan_result.get("steps", [])  # type: ignore[union-attr]

        logger.info(f"Review plan generated with {len(plan_steps)} steps")
        return {"plan": plan_steps}

    except Exception as exc:
        logger.exception("Failed to create review plan: {}", exc)
        return {
            "plan": [
                "理解用户问题并识别目标与约束",
                "检索知识库中相关笔记、文档或报错记录",
                "整理可执行的解决步骤并标注缺失信息",
                "生成总结和后续复习建议",
            ]
        }
