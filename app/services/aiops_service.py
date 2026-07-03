"""Review Agent Plan-Execute-Replan service.

The filename is kept for compatibility with the original template, but the
runtime behavior now targets personal learning and technical problem solving.
"""

from textwrap import dedent
from typing import Any, AsyncGenerator, Dict, List, Tuple

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langchain_core.messages import HumanMessage
from langchain_qwq import ChatQwen
from loguru import logger

from app.agent.aiops import PlanExecuteState, executor, planner, replanner
from app.config import config
from app.services.conversation_history_service import conversation_history_service
from app.services.entity_memory_service import entity_memory_service


NODE_PLANNER = "planner"
NODE_EXECUTOR = "executor"
NODE_REPLANNER = "replanner"


class ReviewAgentService:
    """Problem-solving workflow based on Plan-Execute-Replan."""

    def __init__(self):
        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()
        self.title_model = ChatQwen(
            model=config.rag_model,
            api_key=config.dashscope_api_key,
            base_url=config.dashscope_api_base,
            temperature=0.2,
            streaming=False,
        )
        logger.info("Review Agent service initialized")

    def _build_graph(self):
        workflow = StateGraph(PlanExecuteState)
        workflow.add_node(NODE_PLANNER, planner)
        workflow.add_node(NODE_EXECUTOR, executor)
        workflow.add_node(NODE_REPLANNER, replanner)

        workflow.set_entry_point(NODE_PLANNER)
        workflow.add_edge(NODE_PLANNER, NODE_EXECUTOR)
        workflow.add_edge(NODE_EXECUTOR, NODE_REPLANNER)

        def should_continue(state: PlanExecuteState) -> str:
            if state.get("response"):
                logger.info("Final Review Agent response generated")
                return END

            if state.get("plan"):
                logger.info(f"Continuing review workflow; remaining steps: {len(state['plan'])}")
                return NODE_EXECUTOR

            logger.info("No remaining steps; ending review workflow")
            return END

        workflow.add_conditional_edges(
            NODE_REPLANNER,
            should_continue,
            {
                NODE_EXECUTOR: NODE_EXECUTOR,
                END: END,
            },
        )

        return workflow.compile(checkpointer=self.checkpointer)

    async def review(
        self,
        question: str = "",
        session_id: str = "default",
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Run the problem-solving workflow for a user question."""

        task = self._build_review_task(question, session_id=session_id)
        async for event in self.execute(task, session_id=session_id):
            yield event

    async def diagnose(
        self,
        session_id: str = "default",
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Compatibility wrapper for the original AIOps entry point."""

        async for event in self.review(
            question="请结合当前会话和知识库，分析用户遇到的学习或技术问题并给出解决方案。",
            session_id=session_id,
        ):
            yield event

    async def execute(
        self,
        user_input: str,
        session_id: str = "default",
    ) -> AsyncGenerator[Dict[str, Any], None]:
        logger.info(f"[session {session_id}] Review workflow started")

        try:
            conversation_history_service.create_or_touch_session(session_id)
            conversation_history_service.add_message(session_id, "user", user_input, {"mode": "review"})
            initial_state: PlanExecuteState = {
                "input": user_input,
                "plan": [],
                "past_steps": [],
                "response": "",
            }
            config_dict = {"configurable": {"thread_id": session_id}}

            async for event in self.graph.astream(
                input=initial_state,
                config=config_dict,
                stream_mode="updates",
            ):
                for node_name, node_output in event.items():
                    logger.info(f"Review workflow node completed: {node_name}")

                    if node_name == NODE_PLANNER:
                        yield self._format_planner_event(node_output)
                    elif node_name == NODE_EXECUTOR:
                        yield self._format_executor_event(node_output)
                    elif node_name == NODE_REPLANNER:
                        yield self._format_replanner_event(node_output)

            final_values = self._get_final_values(config_dict)
            summary = final_values.get("response", "")
            past_steps = final_values.get("past_steps", [])
            remaining_plan = final_values.get("plan", [])
            analysis = self._format_analysis(past_steps)
            solution_plan = self._extract_solution_plan(past_steps, remaining_plan)
            conversation_history_service.add_message(session_id, "assistant", summary, {"mode": "review"})
            await self._ensure_session_title(session_id, user_input, summary)
            entity_memory_service.update_from_conversation(user_input, summary)

            yield {
                "type": "complete",
                "stage": "review_complete",
                "message": "问题解决流程完成",
                "analysis": analysis,
                "solution_plan": solution_plan,
                "summary": summary,
                "response": summary,
                # Legacy shape for callers still expecting the old field.
                "diagnosis": {
                    "status": "completed",
                    "report": summary,
                },
            }

            logger.info(f"[session {session_id}] Review workflow completed")

        except Exception as exc:
            logger.exception("[session {}] Review workflow failed: {}", session_id, exc)
            yield {
                "type": "error",
                "stage": "error",
                "message": f"问题解决流程出错: {exc}",
            }

    def _build_review_task(self, question: str, session_id: str = "") -> str:
        problem = question.strip() or "请结合当前会话和知识库，分析用户遇到的学习或技术问题并给出解决方案。"
        memory_context = entity_memory_service.build_context_block()
        problem = f"用户长期偏好与习惯记忆：\n{memory_context}\n\n用户问题：\n{problem}"
        recent_history = self._format_recent_history(session_id)
        problem = f"用户长期偏好与习惯记忆：\n{memory_context}\n\n最近会话历史：\n{recent_history}\n\n用户问题：\n{question.strip() or problem}"
        return dedent(
            f"""
            你是 Review Agent，需要帮助用户解决个人学习或技术问题。

            用户问题：
            {problem}

            工作流要求：
            1. 问题理解：明确用户的问题、上下文、缺失信息和目标。
            2. 知识检索：优先使用知识库检索工具查找课程笔记、技术文档、报错记录或相关资料。
            3. 解决步骤规划：把问题拆成可执行的排查或学习步骤。
            4. 工具调用：需要实时信息、日志、监控、文档或外部资料时，使用可用工具，不要编造数据。
            5. 结果分析：基于已获得的信息解释原因、方案、风险和取舍。
            6. 总结输出：最终使用 Markdown 输出，包含「问题分析」「相关知识」「解决步骤」「结论与复习建议」。

            约束：
            - 如果资料不足，明确说明缺口，并给出下一步需要补充的信息。
            - 不要把问题强行解释成运维告警；这是个人学习问题解决场景。
            - 保持回答结构化、可执行、适合复习沉淀。
            """
        ).strip()

    def _get_final_values(self, config_dict: Dict[str, Any]) -> Dict[str, Any]:
        final_state = self.graph.get_state(config_dict)
        if final_state and final_state.values:
            return dict(final_state.values)
        return {}

    def _format_recent_history(self, session_id: str) -> str:
        if not session_id:
            return "暂无。"
        messages = conversation_history_service.get_messages(session_id)
        if not messages:
            return "暂无。"
        lines = []
        for item in messages[-8:]:
            role = "用户" if item.get("role") == "user" else "助手"
            content = " ".join((item.get("content") or "").split())
            if content:
                lines.append(f"{role}: {content[:300]}")
        return "\n".join(lines) if lines else "暂无。"

    async def _ensure_session_title(self, session_id: str, question: str, answer: str) -> None:
        if not conversation_history_service.should_generate_title(session_id):
            return

        fallback = self._fallback_title(question)
        try:
            prompt = (
                "请根据下面这一轮 Review Agent 对话，为会话生成一个简洁主题标题。"
                "要求：中文为主，最多15个字，不要引号，不要句号。\n\n"
                f"用户问题：{question[:800]}\n\n助手回答：{answer[:1200]}"
            )
            response = await self.title_model.ainvoke([HumanMessage(content=prompt)])
            title = response.content if hasattr(response, "content") else str(response)
            conversation_history_service.update_title(session_id, title or fallback)
        except Exception as exc:
            logger.warning("Failed to generate review session title via model: {}", exc)
            conversation_history_service.update_title(session_id, fallback)

    def _fallback_title(self, question: str) -> str:
        clean = " ".join(question.strip().split())
        return clean[:18] or "新对话"

    def _format_planner_event(self, state: Dict[str, Any] | None) -> Dict[str, Any]:
        if not state:
            return {
                "type": "status",
                "stage": "planner",
                "message": "正在理解问题并制定解决方案...",
            }

        plan = state.get("plan", [])
        return {
            "type": "plan",
            "stage": "plan_created",
            "message": f"解决方案规划已制定，共 {len(plan)} 个步骤",
            "plan": plan,
            "solution_plan": plan,
        }

    def _format_executor_event(self, state: Dict[str, Any] | None) -> Dict[str, Any]:
        if not state:
            return {
                "type": "status",
                "stage": "executor",
                "message": "正在执行当前分析步骤...",
            }

        plan = state.get("plan", [])
        past_steps: List[Tuple[str, str]] = state.get("past_steps", [])

        if not past_steps:
            return {
                "type": "status",
                "stage": "executor",
                "message": "开始执行解决步骤...",
            }

        last_step, last_result = past_steps[-1]
        return {
            "type": "step_complete",
            "stage": "step_executed",
            "message": f"步骤执行完成 ({len(past_steps)}/{len(past_steps) + len(plan)})",
            "current_step": last_step,
            "result_preview": last_result[:500],
            "remaining_steps": len(plan),
        }

    def _format_replanner_event(self, state: Dict[str, Any] | None) -> Dict[str, Any]:
        if not state:
            return {
                "type": "status",
                "stage": "replanner",
                "message": "正在评估信息是否足够...",
            }

        response = state.get("response", "")
        plan = state.get("plan", [])

        if response:
            return {
                "type": "report",
                "stage": "final_report",
                "message": "问题解决报告已生成",
                "report": response,
                "summary": response,
            }

        return {
            "type": "status",
            "stage": "replanner",
            "message": "评估完成，继续执行剩余步骤" if plan else "评估完成，准备生成总结",
            "remaining_steps": len(plan),
        }

    def _format_analysis(self, past_steps: List[Tuple[str, str]]) -> str:
        if not past_steps:
            return ""
        return "\n\n".join(
            f"### 步骤 {index}: {step}\n{result}"
            for index, (step, result) in enumerate(past_steps, start=1)
        )

    def _extract_solution_plan(
        self,
        past_steps: List[Tuple[str, str]],
        remaining_plan: List[str],
    ) -> List[str]:
        executed_steps = [step for step, _ in past_steps]
        return executed_steps + list(remaining_plan)


AIOpsService = ReviewAgentService
review_service = ReviewAgentService()
aiops_service = review_service
