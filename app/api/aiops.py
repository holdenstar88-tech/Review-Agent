"""Review Agent streaming API.

`/api/review` is the primary problem-solving endpoint. `/api/aiops` remains
as a compatibility alias for the original template project.
"""

import json

from fastapi import APIRouter
from loguru import logger
from sse_starlette.sse import EventSourceResponse

from app.models.aiops import ReviewRequest
from app.services.aiops_service import review_service

router = APIRouter()


@router.post("/review")
@router.post("/aiops")
async def review_stream(request: ReviewRequest):
    """Run the Review Agent problem-solving workflow as an SSE stream."""

    session_id = request.session_id or "default"
    question = (request.question or "").strip()
    logger.info(f"[session {session_id}] Review Agent request received: {question[:120]}")

    async def event_generator():
        try:
            async for event in review_service.review(question=question, session_id=session_id):
                yield {
                    "event": "message",
                    "data": json.dumps(event, ensure_ascii=False),
                }

                if event.get("type") in {"complete", "error"}:
                    break

            logger.info(f"[session {session_id}] Review Agent stream completed")

        except Exception as exc:
            logger.error(
                f"[session {session_id}] Review Agent stream failed: {exc}",
                exc_info=True,
            )
            yield {
                "event": "message",
                "data": json.dumps(
                    {
                        "type": "error",
                        "stage": "exception",
                        "message": f"问题分析异常: {exc}",
                    },
                    ensure_ascii=False,
                ),
            }

    return EventSourceResponse(event_generator())
