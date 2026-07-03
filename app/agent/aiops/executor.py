"""Executor node for one Review Agent plan step."""

from typing import Any, Dict, List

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
    logger.info("Current review step: {}", task)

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
                    "You are the execution node of Review Agent. Finish the current problem-solving step. "
                    "Prefer knowledge-base and MCP tools for factual evidence. "
                    "If tools cannot provide enough evidence, state the missing information clearly. "
                    "Do not invent logs, documents, metrics, or conclusions. "
                    "Focus on the current step and explain how it contributes to the final answer."
                )
            ),
            HumanMessage(content=f"Execute this step: {task}"),
        ]

        llm_response = await llm_with_tools.ainvoke(messages)

        tool_evidence: List[str] = []
        if hasattr(llm_response, "tool_calls") and llm_response.tool_calls:
            logger.info("Executing {} tool calls", len(llm_response.tool_calls))
            messages.append(llm_response)
            tool_messages = await tool_node.ainvoke({"messages": messages})
            messages.extend(tool_messages["messages"])
            tool_evidence = _format_tool_evidence(llm_response.tool_calls, tool_messages["messages"])
            final_response = await llm_with_tools.ainvoke(messages)
            result = final_response.content if hasattr(final_response, "content") else str(final_response)
        else:
            result = llm_response.content if hasattr(llm_response, "content") else str(llm_response)

        if tool_evidence:
            result = f"{result}\n\n## Tool Evidence\n" + "\n".join(tool_evidence)
        else:
            result = (
                f"{result}\n\n## Tool Evidence\n"
                "- No tool call was made for this step; conclusion is based on model reasoning and prior context."
            )

        logger.info("Review step completed, result length={}", len(result))
        return {
            "plan": plan[1:],
            "past_steps": [(task, result)],
        }

    except Exception as exc:
        logger.exception("Review step failed: {}", exc)
        return {
            "plan": plan[1:],
            "past_steps": [(task, f"Step execution failed: {exc}")],
        }


def _format_tool_evidence(tool_calls: List[Dict[str, Any]], tool_messages: List[Any]) -> List[str]:
    """Create a compact evidence log from tool calls and returned tool messages."""

    evidence: List[str] = []
    for index, tool_call in enumerate(tool_calls, start=1):
        tool_name = tool_call.get("name", "unknown_tool") if isinstance(tool_call, dict) else "unknown_tool"
        tool_args = tool_call.get("args", {}) if isinstance(tool_call, dict) else {}
        evidence.append(f"- Tool {index}: `{tool_name}` args={tool_args}")

    for index, message in enumerate(tool_messages, start=1):
        content = getattr(message, "content", str(message))
        content_text = str(content).replace("\n", " ")
        if len(content_text) > 800:
            content_text = content_text[:800] + "..."
        evidence.append(f"- Result {index}: {content_text}")

    return evidence
