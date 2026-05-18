"""Review Agent request and response models.

The original AIOps names are kept as aliases so the old `/api/aiops`
compatibility route can continue to work.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ReviewRequest(BaseModel):
    """Problem-solving request for the Review Agent."""

    session_id: Optional[str] = Field(
        default="default",
        alias="sessionId",
        description="Conversation ID used to track the review workflow.",
    )
    question: Optional[str] = Field(
        default="",
        description="The learning or technical problem to analyze and solve.",
    )

    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "session_id": "session-123",
                "question": "为什么我的 LangGraph 工具调用结果没有进入最终回答？",
            }
        }


class ReviewResult(BaseModel):
    """Structured result produced by the problem-solving workflow."""

    analysis: str = Field(default="", description="Problem understanding and evidence.")
    solution_plan: List[str] = Field(default_factory=list, description="Executed or planned steps.")
    summary: str = Field(default="", description="Final Markdown answer.")


class ReviewResponse(BaseModel):
    """Non-streaming response shape for Review Agent results."""

    code: int = 200
    message: str = "success"
    data: Dict[str, Any]

    class Config:
        json_schema_extra = {
            "example": {
                "code": 200,
                "message": "success",
                "data": {
                    "status": "completed",
                    "analysis": "已识别问题涉及工具调用结果未被后续节点消费。",
                    "solution_plan": ["检查状态定义", "检查 Executor 输出", "检查 Replanner 输入"],
                    "summary": "# 问题分析\n...",
                },
            }
        }


# Backward-compatible aliases for existing imports and OpenAPI references.
AIOpsRequest = ReviewRequest
DiagnosisResponse = ReviewResponse
