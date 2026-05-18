"""Replanner node for the Review Agent workflow."""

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


class Response(BaseModel):
    """Final response format."""

    response: str = Field(description="Final Markdown answer for the user.")


class Act(BaseModel):
    """Replanning decision format."""

    action: str = Field(
        description="One of: 'continue', 'replan', or 'respond'."
    )
    new_steps: List[str] = Field(
        default_factory=list,
        description="Replacement steps when action is 'replan'.",
    )


replanner_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            dedent(
                """
                你是 Review Agent 的评估与重规划节点，需要根据已执行步骤判断下一步。

                可用工具：
                {tools_description}

                决策规则：
                - respond：信息已经足够回答用户问题，或已执行步骤 >= 3 且关键证据基本完整。
                - continue：剩余步骤仍然必要，并且能补充关键事实或解释。
                - replan：原计划明显跑偏、遗漏关键路径，或检索结果显示需要换方向。

                约束：
                - 优先尽早输出可用结论，不要为了追求完美无限执行。
                - replan 时新步骤数量不能超过当前剩余步骤数量。
                - 已执行步骤 >= 5 时不要再 replan，直接生成最终回答。
                - 这是学习/技术问题解决场景，不要生成运维告警诊断结论。
                """
            ).strip(),
        ),
        ("placeholder", "{messages}"),
    ]
)


response_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            dedent(
                """
                根据用户问题和已执行步骤，生成最终 Markdown 回答。

                输出结构必须包含：
                # 问题分析
                说明你对用户问题的理解、关键上下文和可能原因。

                # 相关知识
                总结知识库、工具结果或已有资料中最相关的信息；没有资料时如实说明。

                # 解决步骤
                给出可执行步骤，尽量按先后顺序排列。

                # 结论与复习建议
                总结答案，并给出后续复习、验证或补充资料建议。

                要求：
                - 基于已获得的信息回答，不要编造事实。
                - 如果信息不足，明确说明缺口。
                - 保持清晰、具体、适合个人学习沉淀。
                """
            ).strip(),
        ),
        ("placeholder", "{messages}"),
    ]
)


async def replanner(state: PlanExecuteState) -> Dict[str, Any]:
    """Continue, replan, or generate the final Review Agent response."""

    logger.info("=== Review Replanner: evaluating next action ===")
    input_text = state.get("input", "")
    plan = state.get("plan", [])
    past_steps = state.get("past_steps", [])

    llm = ChatQwen(
        model=config.review_model,
        api_key=config.dashscope_api_key,
        base_url=config.dashscope_api_base,
        temperature=0,
    )

    max_steps = 8
    if len(past_steps) >= max_steps:
        logger.warning(f"Max review steps reached: {len(past_steps)}")
        return await _generate_response(state, llm)

    if not plan:
        logger.info("No remaining review steps; generating final response")
        return await _generate_response(state, llm)

    try:
        local_tools = [get_current_time, retrieve_knowledge]
        mcp_tools = []
        if config.enable_mcp:
            try:
                from app.agent.mcp_client import get_mcp_client_with_retry

                mcp_client = await get_mcp_client_with_retry()
                mcp_tools = await mcp_client.get_tools()
            except Exception as exc:
                logger.warning("Skipping MCP tools during replanning: {}", exc)
        tools_description = format_tools_description(local_tools + mcp_tools)
    except Exception as exc:
        logger.warning("Failed to load tool descriptions: {}", exc)
        tools_description = "无法获取工具列表。"

    steps_summary = "\n\n".join(
        f"步骤: {step}\n结果: {str(result)[:600]}"
        for step, result in past_steps
    )

    replanner_chain = replanner_prompt | llm.with_structured_output(Act)

    try:
        act = await replanner_chain.ainvoke(
            {
                "messages": [
                    ("user", f"原始任务:\n{input_text}"),
                    ("user", f"已执行步骤:\n{steps_summary or '暂无'}"),
                    ("user", f"剩余计划:\n{', '.join(plan)}"),
                    ("user", f"已执行 {len(past_steps)} 个步骤，请优先判断是否可以 respond。"),
                ],
                "tools_description": tools_description,
            }
        )

        if isinstance(act, Act):
            action = act.action
            new_steps = act.new_steps
        else:
            action = act.get("action", "continue")  # type: ignore[union-attr]
            new_steps = act.get("new_steps", [])  # type: ignore[union-attr]

        logger.info(f"Review replanner decision: {action}")

        if action == "respond" or len(past_steps) >= 5:
            return await _generate_response(state, llm)

        if action == "replan":
            if len(new_steps) > len(plan):
                new_steps = new_steps[: len(plan)]
            return {"plan": new_steps} if new_steps else {}

        return {}

    except Exception as exc:
        logger.exception("Review replanning failed: {}", exc)
        return {}


async def _generate_response(state: PlanExecuteState, llm: ChatQwen) -> Dict[str, Any]:
    """Generate the final Review Agent response."""

    input_text = state.get("input", "")
    past_steps = state.get("past_steps", [])
    execution_history = "\n\n".join(
        f"### 步骤: {step}\n**结果:**\n{result}"
        for step, result in past_steps
    )

    response_chain = response_prompt | llm.with_structured_output(Response)

    try:
        response_obj = await response_chain.ainvoke(
            {
                "messages": [
                    ("user", f"原始任务:\n{input_text}"),
                    ("user", f"执行历史:\n{execution_history or '暂无执行历史'}"),
                    ("user", "请生成最终 Review Agent 回答。"),
                ]
            }
        )

        if isinstance(response_obj, Response):
            final_response = response_obj.response
        else:
            final_response = response_obj.get("response", "")  # type: ignore[union-attr]

        logger.info(f"Final review response generated, length={len(final_response)}")
        return {"response": final_response}

    except Exception as exc:
        logger.exception("Failed to generate final review response: {}", exc)
        return {
            "response": dedent(
                f"""
                # 问题分析
                {input_text}

                # 相关知识
                由于最终回答生成失败，以下仅保留已执行步骤结果。

                # 解决步骤
                {_format_simple_steps(past_steps)}

                # 结论与复习建议
                系统未能生成完整总结，请根据以上步骤结果继续补充信息或重试。
                """
            ).strip()
        }


def _format_simple_steps(past_steps: list) -> str:
    if not past_steps:
        return "暂无已执行步骤。"

    return "\n".join(
        f"{index}. **{step}**\n   {str(result)[:300]}"
        for index, (step, result) in enumerate(past_steps, start=1)
    )
