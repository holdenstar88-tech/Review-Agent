"""Executor node for one Review Agent plan step."""

from typing import Any, Dict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_qwq import ChatQwen
from langgraph.prebuilt import ToolNode
from loguru import logger

from app.config import config
from app.tools import get_current_time, retrieve_knowledge

from .state import PlanExecuteState


async def executor(state: PlanExecuteState) -> Dict[str, Any]:
    """Execute the next step in the current solution plan."""

    logger.info("=== Review Executor: executing next step ===")
    plan = state.get("plan", [])

    if not plan:
        logger.info("No review plan steps to execute")
        return {}

    task = plan[0]
    logger.info(f"Current review step: {task}")

    try:
        local_tools = [get_current_time, retrieve_knowledge]
        mcp_tools = []
        if config.enable_mcp:
            try:
                from app.agent.mcp_client import get_mcp_client_with_retry

                mcp_client = await get_mcp_client_with_retry()
                mcp_tools = await mcp_client.get_tools()
            except Exception as exc:
                logger.warning("Skipping MCP tools during execution: {}", exc)
        all_tools = local_tools + mcp_tools

        llm = ChatQwen(
            model=config.review_model,
            api_key=config.dashscope_api_key,
            base_url=config.dashscope_api_base,
            temperature=0,
        )
        llm_with_tools = llm.bind_tools(all_tools)
        tool_node = ToolNode(all_tools)

        messages = [
            SystemMessage(
                content=(
                    "你是 Review Agent 的执行节点，负责完成当前问题解决步骤。"
                    "请优先使用知识库检索工具和可用 MCP 工具获取事实依据。"
                    "如果工具无法提供足够信息，要明确说明信息缺口。"
                    "不要编造日志、文档、指标或结论。"
                    "输出应聚焦当前步骤，并说明它对最终解决方案的贡献。"
                )
            ),
            HumanMessage(content=f"请执行当前步骤：{task}"),
        ]

        llm_response = await llm_with_tools.ainvoke(messages)

        if hasattr(llm_response, "tool_calls") and llm_response.tool_calls:
            logger.info(f"Executing {len(llm_response.tool_calls)} tool calls")
            messages.append(llm_response)
            tool_messages = await tool_node.ainvoke({"messages": messages})
            messages.extend(tool_messages["messages"])
            final_response = await llm_with_tools.ainvoke(messages)
            result = final_response.content if hasattr(final_response, "content") else str(final_response)
        else:
            result = llm_response.content if hasattr(llm_response, "content") else str(llm_response)

        logger.info(f"Review step completed, result length={len(result)}")
        return {
            "plan": plan[1:],
            "past_steps": [(task, result)],
        }

    except Exception as exc:
        logger.exception("Review step failed: {}", exc)
        return {
            "plan": plan[1:],
            "past_steps": [(task, f"步骤执行失败: {exc}")],
        }
