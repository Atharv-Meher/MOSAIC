"""Central budget tracker and workflow state transition guard (06-agent-runtime.md)."""

from __future__ import annotations

import time

from mosaic_core.domain.errors import BudgetExhaustedError, ValidationError
from mosaic_core.domain.models import ALLOWED_TRANSITIONS, BudgetUsage, RunBudget, RunStatus


def assert_transition(current: RunStatus, target: RunStatus) -> RunStatus:
    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ValidationError(
            f"Invalid run state transition: {current.value} -> {target.value}",
            details={"from": current.value, "to": target.value},
        )
    return target


class BudgetTracker:
    """Centrally tracks and enforces run resource budgets."""

    def __init__(self, budget: RunBudget) -> None:
        self.budget = budget
        self.usage = BudgetUsage()
        self._start = time.monotonic()

    def elapsed_seconds(self) -> float:
        self.usage.wall_time_seconds = round(time.monotonic() - self._start, 4)
        return self.usage.wall_time_seconds

    def check_wall_time(self) -> None:
        if self.elapsed_seconds() > self.budget.max_wall_time_seconds:
            raise BudgetExhaustedError(
                f"Wall-clock budget exceeded ({self.budget.max_wall_time_seconds}s)"
            )

    def consume_tool_call(self, count: int = 1) -> None:
        self.check_wall_time()
        if self.usage.tool_calls + count > self.budget.max_tool_calls:
            raise BudgetExhaustedError(
                f"Tool call budget exceeded ({self.budget.max_tool_calls})"
            )
        self.usage.tool_calls += count

    def consume_model_call(self, count: int = 1, *, input_tokens: int = 0, output_tokens: int = 0) -> None:
        self.check_wall_time()
        if self.usage.model_calls + count > self.budget.max_model_calls:
            raise BudgetExhaustedError(
                f"Model call budget exceeded ({self.budget.max_model_calls})"
            )
        self.usage.model_calls += count
        self.usage.input_tokens += input_tokens
        self.usage.output_tokens += output_tokens

    def consume_retrieval_iteration(self) -> None:
        self.check_wall_time()
        if self.usage.retrieval_iterations + 1 > self.budget.max_retrieval_iterations:
            raise BudgetExhaustedError(
                f"Retrieval iteration budget exceeded ({self.budget.max_retrieval_iterations})"
            )
        self.usage.retrieval_iterations += 1

    def consume_retry(self) -> None:
        self.check_wall_time()
        if self.usage.retries + 1 > self.budget.max_retries:
            raise BudgetExhaustedError(f"Retry budget exceeded ({self.budget.max_retries})")
        self.usage.retries += 1
