"""State definition for the Review Agent Plan-Execute-Replan workflow."""

import operator
from typing import Annotated, List, TypedDict


class PlanExecuteState(TypedDict):
    """Shared state passed through planner, executor, and replanner nodes."""

    input: str
    plan: List[str]
    past_steps: Annotated[List[tuple], operator.add]
    response: str
