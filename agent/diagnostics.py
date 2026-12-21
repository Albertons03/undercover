"""Safe classification of agent execution failures."""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from langchain.agents.middleware import (
    AgentMiddleware,
    AgentState,
    ModelRequest,
    ModelResponse,
    ToolCallRequest,
)
from langchain.agents.structured_output import StructuredOutputError
from langchain_core.messages import ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

MIN_HTTP_STATUS = 100
MAX_HTTP_STATUS = 599
RUN_UUID_VERSION = 4
SAFE_EXCEPTION_NAMES = frozenset(
    {
        "APIConnectionError",
        "APIStatusError",
        "APITimeoutError",
        "AuthenticationError",
        "BadRequestError",
        "ConnectError",
        "GraphRecursionError",
        "HTTPStatusError",
        "InternalServerError",
        "KeyError",
        "MultipleStructuredOutputsError",
        "OpenAIAPIError",
        "OpenAIConnectionError",
        "OpenAIInvalidRequestError",
        "OpenAIRateLimitError",
        "OpenAITimeoutError",
        "RateLimitError",
        "ReadTimeout",
        "RuntimeError",
        "StructuredOutputValidationError",
        "TimeoutError",
        "TypeError",
        "ValidationError",
        "ValueError",
    }
)


def safe_run_id(value: str) -> str:
    """Return only a canonical generated run ID."""
    try:
        parsed = UUID(value)
    except ValueError:
        return "unavailable"
    if parsed.version != RUN_UUID_VERSION or str(parsed) != value:
        return "unavailable"
    return value


class FailureOrigins(AgentMiddleware[AgentState[Any], Any, Any]):
    """Track where a propagated exception crossed the agent graph."""

    def __init__(self) -> None:
        self.model_errors: list[Exception] = []
        self.tool_errors: list[Exception] = []

    async def awrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], Awaitable[ModelResponse[Any]]],
    ) -> ModelResponse[Any]:
        """Track model-node failures without changing their behavior."""
        try:
            return await handler(request)
        except Exception as error:
            self.model_errors.append(error)
            raise

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        """Track graph tool failures without changing their behavior."""
        try:
            return await handler(request)
        except Exception as error:
            self.tool_errors.append(error)
            raise

    def origin(self, error: Exception) -> str:
        """Identify only the boundary that raised the same exception."""
        if any(error is item for item in self.tool_errors):
            return "graph_tool_execution"
        if any(error is item for item in self.model_errors):
            return "model_invocation"
        return "agent_execution"


def failure_category(
    error: Exception, stage: str, origins: FailureOrigins
) -> tuple[str, str]:
    """Classify a failure without changing the exception or recovery."""
    if isinstance(error, TimeoutError):
        return "execution_limit", "timeout"
    if isinstance(error, GraphRecursionError):
        return "execution_limit", "execution_limit"
    if stage == "agent_execution":
        if isinstance(error, StructuredOutputError):
            stage = "structured_output_validation"
        else:
            stage = origins.origin(error)
    return stage, "agent_error" if stage == "agent_preparation" else stage


def safe_error_metadata(error: BaseException) -> tuple[str, str, int | None]:
    """Return bounded allowlisted exception names and an HTTP status, if present."""
    names: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    status: int | None = None
    for _ in range(4):
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        name = type(current).__name__
        names.append(name if name in SAFE_EXCEPTION_NAMES else "OtherError")
        candidate = getattr(current, "status_code", None)
        if candidate is None:
            response = getattr(current, "response", None)
            candidate = getattr(response, "status_code", None)
        if (
            status is None
            and type(candidate) is int
            and MIN_HTTP_STATUS <= candidate <= MAX_HTTP_STATUS
        ):
            status = candidate
        current = current.__cause__ or (
            None if current.__suppress_context__ else current.__context__
        )
    return names[0], ",".join(names), status
