"""RAG Agent 服务 - 基于 LangGraph 的智能代理

使用 langchain_qwq 的 ChatQwen 原生集成，
支持真正的流式输出和更好的模型适配。
"""

from typing import Annotated, Any, AsyncGenerator, Dict, Sequence

from langchain.agents import create_agent
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
)
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from loguru import logger
from typing_extensions import TypedDict
from langchain_qwq import ChatQwen

from app.config import config
from app.services.conversation_history_service import conversation_history_service
from app.services.entity_memory_service import entity_memory_service
from app.tools import get_current_time, retrieve_knowledge


def _format_exception(error: BaseException) -> str:
    if isinstance(error, BaseExceptionGroup):
        parts = [f"{type(error).__name__}: {error}"]
        for index, sub_error in enumerate(error.exceptions, start=1):
            parts.append(f"sub-exception {index}: {_format_exception(sub_error)}")
        return " | ".join(parts)
    return f"{type(error).__name__}: {error}"

# 阿里千问大模型和langchain集成参考： https://docs.langchain.com/oss/python/integrations/chat/qwen
# 注意：需要配置环境变量 DASHSCOPE_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1 否则默认访问的是新加坡站点
# 同时也需要配置环境变量 DASHSCOPE_API_KEY=your_api_key


class AgentState(TypedDict):
    """Agent 状态"""
    messages: Annotated[Sequence[BaseMessage], add_messages]


def trim_messages_middleware(state: AgentState) -> dict[str, Any] | None:
    """
    修剪消息历史，只保留最近的几条消息以适应上下文窗口

    策略：
    - 保留第一条系统消息（System Message）
    - 保留最近的 6 条消息（3 轮对话）
    - 当消息少于等于 7 条时，不做修剪

    Args:
        state: Agent 状态

    Returns:
        包含修剪后消息的字典，如果无需修剪则返回 None
    """
    messages = state["messages"]

    # 如果消息数量较少，无需修剪
    if len(messages) <= 7:
        return None

    # 提取第一条系统消息
    first_msg = messages[0]

    # 保留最近的 6 条消息（确保包含完整的对话轮次）
    recent_messages = messages[-6:] if len(messages) % 2 == 0 else messages[-7:]

    # 构建新的消息列表
    new_messages = [first_msg] + list(recent_messages)

    logger.debug(f"修剪消息历史: {len(messages)} -> {len(new_messages)} 条")

    return {
        "messages": [
            RemoveMessage(id=REMOVE_ALL_MESSAGES),
            *new_messages
        ]
    }


def _extract_stream_text(token: BaseMessage) -> str:
    """Extract text from different LangChain streaming message shapes."""

    content_blocks = getattr(token, "content_blocks", None)
    if isinstance(content_blocks, list):
        parts: list[str] = []
        for block in content_blocks:
            if isinstance(block, dict) and block.get("type") in {"text", "text_delta"}:
                parts.append(str(block.get("text") or block.get("data") or ""))
            elif isinstance(block, str):
                parts.append(block)
        text = "".join(parts)
        if text:
            return text

    content = getattr(token, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") in {"text", "text_delta"}:
                parts.append(str(block.get("text") or block.get("data") or ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)

    return str(content) if content else ""


def _extract_last_ai_text_from_checkpoint(checkpointer: MemorySaver, config_dict: dict[str, Any]) -> str:
    """Return the latest AI message text saved by LangGraph, if streaming chunks were empty."""

    checkpoint_tuple = checkpointer.get(config_dict)
    if not checkpoint_tuple:
        return ""

    if hasattr(checkpoint_tuple, "checkpoint"):
        checkpoint_data = checkpoint_tuple.checkpoint  # type: ignore[attr-defined]
    else:
        checkpoint_data = checkpoint_tuple[0] if checkpoint_tuple else {}

    messages = checkpoint_data.get("channel_values", {}).get("messages", [])
    for message in reversed(messages):
        if type(message).__name__ in {"AIMessage", "AIMessageChunk"}:
            text = _extract_stream_text(message)
            if text:
                return text

    return ""


class RagAgentService:
    """RAG Agent 服务 - 使用 LangGraph + ChatQwen 原生集成"""

    def __init__(self, streaming: bool = True):
        """初始化 RAG Agent 服务

        Args:
            streaming: 是否启用流式输出，默认为 True
        """
        self.model_name = config.rag_model
        self.streaming = streaming
        self.system_prompt = self._build_system_prompt()


        self.model = ChatQwen(
            model=self.model_name,
            api_key=config.dashscope_api_key,
            base_url=config.dashscope_api_base,
            temperature=0.7,
            streaming=streaming,
        )

        # 定义基础工具
        self.tools = [retrieve_knowledge, get_current_time]

        # MCP 客户端（延迟初始化，使用全局管理）
        self.mcp_tools: list = []

        # 创建内存检查点（用于会话管理）
        self.checkpointer = MemorySaver()

        # Agent 初始化（会在异步方法中完成）
        self.agent = None
        self._agent_initialized = False

        logger.info(f"RAG Agent 服务初始化完成 (ChatQwen), model={self.model_name}, streaming={streaming}")

    async def _initialize_agent(self):
        """异步初始化 Agent（包括 MCP 工具）"""
        if self._agent_initialized:
            return

        if config.enable_mcp:
            try:
                from app.agent.mcp_client import get_mcp_client_with_retry

                mcp_client = await get_mcp_client_with_retry()
                mcp_tools = await mcp_client.get_tools()
                logger.info(f"成功加载 {len(mcp_tools)} 个 MCP 工具")
                self.mcp_tools = mcp_tools
            except Exception as exc:
                logger.warning(f"Skipping MCP tools in RAG agent: {exc}")

        # 合并所有工具
        all_tools = self.tools + self.mcp_tools

        self.agent = create_agent(
            self.model,
            tools=all_tools,
            checkpointer=self.checkpointer,
        )

        self._agent_initialized = True


        if all_tools:
            tool_names = [tool.name if hasattr(tool, "name") else str(tool) for tool in all_tools]
            logger.info(f"可用工具列表: {', '.join(tool_names)}")

    def _build_system_prompt(self) -> str:
        """
        构建系统提示词

        注意：LangChain 框架会自动将工具信息传递给 LLM，
        因此系统提示词中无需列举具体的工具列表。

        Returns:
            str: 系统提示词
        """
        from textwrap import dedent

        return dedent("""
            你是一个专业的AI助手，能够使用多种工具来帮助用户解决问题。

            工作原则:
            1. 理解用户需求，选择合适的工具来完成任务
            2. 当需要获取实时信息或专业知识时，主动使用相关工具
            3. 基于工具返回的结果提供准确、专业的回答
            4. 如果工具无法提供足够信息，请诚实地告知用户

            回答要求:
            - 保持友好、专业的语气
            - 回答简洁明了，重点突出
            - 基于事实，不编造信息
            - 如有不确定的地方，明确说明

            请根据用户的问题，灵活使用可用工具，提供高质量的帮助。
        """).strip()

    def _build_messages(self, question: str, session_id: str = "") -> list[BaseMessage]:
        memory_context = entity_memory_service.build_context_block()
        messages: list[BaseMessage] = [
            SystemMessage(content=f"{self.system_prompt}\n\n{memory_context}"),
        ]

        if session_id:
            persisted_history = conversation_history_service.get_messages(session_id)
            if persisted_history and persisted_history[-1].get("role") == "user":
                if persisted_history[-1].get("content") == question:
                    persisted_history = persisted_history[:-1]
            for item in persisted_history[-12:]:
                content = item.get("content") or ""
                if not content:
                    continue
                if item.get("role") == "user":
                    messages.append(HumanMessage(content=content))
                elif item.get("role") == "assistant":
                    messages.append(AIMessage(content=content))

        messages.append(HumanMessage(content=question))
        return messages

    async def query(
        self,
        question: str,
        session_id: str,
    ) -> str:
        """
        非流式处理用户问题（一次性返回完整答案）

        Args:
            question: 用户问题
            session_id: 会话ID（作为 thread_id）

        Returns:
            str: 完整答案
        """
        try:
            await self._initialize_agent()
            conversation_history_service.create_or_touch_session(session_id)
            conversation_history_service.add_message(session_id, "user", question)

            logger.info(f"[会话 {session_id}] RAG Agent 收到查询（非流式）: {question}")

            messages = self._build_messages(question, session_id)

            # 构建 Agent 输入
            agent_input = {"messages": messages}

            # 配置 thread_id（用于会话持久化）
            config_dict = {
                "configurable": {
                    "thread_id": session_id
                }
            }

            result = await self.agent.ainvoke(
                input=agent_input,
                config=config_dict,
            )

            # 提取最终答案
            messages_result = result.get("messages", [])
            if messages_result:
                last_message = messages_result[-1]
                answer = last_message.content if hasattr(last_message, 'content') else str(last_message)

                # 记录工具调用
                if hasattr(last_message, "tool_calls") and last_message.tool_calls:
                    tool_names = [tc.get("name", "unknown") for tc in last_message.tool_calls]
                    logger.info(f"[会话 {session_id}] Agent 调用了工具: {tool_names}")

                logger.info(f"[会话 {session_id}] RAG Agent 查询完成（非流式）")
                conversation_history_service.add_message(session_id, "assistant", answer)
                await self._ensure_session_title(session_id, question, answer)
                entity_memory_service.update_from_conversation(question, answer)
                return answer

            logger.warning(f"[会话 {session_id}] Agent 返回结果为空")
            return ""

        except Exception as e:
            logger.error(f"[会话 {session_id}] RAG Agent 查询失败（非流式）: {e}")
            raise

    async def query_stream(
        self,
        question: str,
        session_id: str,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        流式处理用户问题（逐步返回答案片段）

        Args:
            question: 用户问题
            session_id: 会话ID（作为 thread_id）

        Yields:
            Dict[str, Any]: 包含流式数据的字典
                - type: "content" | "tool_call" | "complete" | "error"
                - data: 具体内容
        """
        try:
            await self._initialize_agent()
            conversation_history_service.create_or_touch_session(session_id)
            conversation_history_service.add_message(session_id, "user", question)

            logger.info(f"[会话 {session_id}] RAG Agent 收到查询（流式）: {question}")

            messages = self._build_messages(question, session_id)

            # 构建 Agent 输入
            agent_input = {"messages": messages}

            # 配置 thread_id（用于会话持久化）
            config_dict = {
                "configurable": {
                    "thread_id": session_id
                }
            }

            full_answer = ""
            async for token, metadata in self.agent.astream(
                input=agent_input,
                config=config_dict,
                stream_mode="messages",
            ):
                node_name = metadata.get('langgraph_node', 'unknown') if isinstance(metadata, dict) else 'unknown'
                message_type = type(token).__name__

                if message_type in ("AIMessage", "AIMessageChunk"):
                    text_content = _extract_stream_text(token)
                    if text_content and (message_type == "AIMessageChunk" or not full_answer):
                        full_answer += text_content
                        yield {
                            "type": "content",
                            "data": text_content,
                            "node": node_name
                        }

            logger.info(f"[会话 {session_id}] RAG Agent 查询完成（流式）")
            if not full_answer:
                full_answer = _extract_last_ai_text_from_checkpoint(self.checkpointer, config_dict)
                if full_answer:
                    yield {
                        "type": "content",
                        "data": full_answer,
                        "node": "checkpoint"
                    }

            yield {"type": "complete", "data": {"answer": full_answer}}
            conversation_history_service.add_message(session_id, "assistant", full_answer)
            await self._ensure_session_title(session_id, question, full_answer)
            entity_memory_service.update_from_conversation(question, full_answer)

        except Exception as e:
            logger.error(f"[会话 {session_id}] RAG Agent 查询失败（流式）: {e}")
            yield {
                "type": "error",
                "data": str(e)
            }
            raise

    async def _ensure_session_title(self, session_id: str, question: str, answer: str) -> None:
        if not conversation_history_service.should_generate_title(session_id):
            return

        fallback = self._fallback_title(question)
        try:
            title_prompt = (
                "请根据下面这一轮对话，为会话生成一个简洁主题标题。"
                "要求：中文为主，最多15个字，不要引号，不要句号。\n\n"
                f"用户问题：{question[:800]}\n\n助手回答：{answer[:1200]}"
            )
            response = await self.model.ainvoke([HumanMessage(content=title_prompt)])
            title = response.content if hasattr(response, "content") else str(response)
            conversation_history_service.update_title(session_id, title or fallback)
        except Exception as exc:
            logger.warning("Failed to generate session title via model: {}", exc)
            conversation_history_service.update_title(session_id, fallback)

    def _fallback_title(self, question: str) -> str:
        clean = " ".join(question.strip().split())
        return clean[:18] or "新对话"

    def get_session_history(self, session_id: str) -> list:
        """
        获取会话历史（从 MemorySaver checkpointer 中读取）

        Args:
            session_id: 会话ID（即 thread_id）

        Returns:
            list: 消息历史列表 [{"role": "user|assistant", "content": "...", "timestamp": "..."}]
        """
        try:
            persisted_history = conversation_history_service.get_messages(session_id)
            if persisted_history:
                logger.info(f"Loaded persisted chat history: {session_id}, messages={len(persisted_history)}")
                return persisted_history
            # 使用 checkpointer 的 get 方法获取最新的检查点
            config = {"configurable": {"thread_id": session_id}}
            
            # 获取该 thread 的最新检查点
            checkpoint_tuple = self.checkpointer.get(config)
            
            if not checkpoint_tuple:
                logger.info(f"获取会话历史: {session_id}, 消息数量: 0")
                return []
            
            # checkpoint_tuple 可能是命名元组或普通元组，安全地提取 checkpoint
            # 通常第一个元素是 checkpoint 数据
            if hasattr(checkpoint_tuple, 'checkpoint'):
                checkpoint_data = checkpoint_tuple.checkpoint  # type: ignore
            else:
                # 如果是普通元组，第一个元素是 checkpoint
                checkpoint_data = checkpoint_tuple[0] if checkpoint_tuple else {}
            
            # 从检查点中提取消息
            messages = checkpoint_data.get("channel_values", {}).get("messages", [])
            
            # 转换为前端需要的格式
            history = []
            for msg in messages:
                # 跳过系统消息
                if isinstance(msg, SystemMessage):
                    continue
                    
                role = "user" if isinstance(msg, HumanMessage) else "assistant"
                content = msg.content if hasattr(msg, 'content') else str(msg)
                
                # 提取时间戳（如果有的话）
                timestamp = getattr(msg, 'timestamp', None)
                if timestamp:
                    history.append({
                        "role": role,
                        "content": content,
                        "timestamp": timestamp
                    })
                else:
                    from datetime import datetime
                    history.append({
                        "role": role,
                        "content": content,
                        "timestamp": datetime.now().isoformat()
                    })
            
            logger.info(f"获取会话历史: {session_id}, 消息数量: {len(history)}")
            return history
            
        except Exception as e:
            logger.error(f"获取会话历史失败: {session_id}, 错误: {e}")
            return []

    def clear_session(self, session_id: str) -> bool:
        """
        清空会话历史（从 MemorySaver checkpointer 中删除）

        Args:
            session_id: 会话ID（即 thread_id）

        Returns:
            bool: 是否成功
        """
        try:
            # 使用 checkpointer 的 delete_thread 方法删除该 thread 的所有检查点
            conversation_history_service.clear_session(session_id)
            self.checkpointer.delete_thread(session_id)
            
            logger.info(f"已清除会话历史: {session_id}")
            return True
            
        except Exception as e:
            logger.error(f"清空会话历史失败: {session_id}, 错误: {e}")
            return False

    async def cleanup(self):
        """清理资源"""
        try:
            logger.info("清理 RAG Agent 服务资源...")
            # MCP 客户端由全局管理器统一管理，无需手动清理
            logger.info("RAG Agent 服务资源已清理")
        except Exception as e:
            logger.error(f"清理资源失败: {e}")


# 全局单例 - 启用流式输出
rag_agent_service = RagAgentService(streaming=True)
