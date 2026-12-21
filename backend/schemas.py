"""Request schemas for claim decisions and payments."""

import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ItemCalculation(BaseModel):
    """An individual item and its eligible amount in cents."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    claimed_cents: int = Field(ge=0, strict=True)
    eligible_cents: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def check_eligible(self) -> Self:
        """Check that the eligible amount does not exceed the claim."""
        if self.eligible_cents > self.claimed_cents:
            raise ValueError("Eligible amount cannot exceed the claimed amount")
        return self


class Calculation(BaseModel):
    """Itemized calculation of an approved payout in cents."""

    model_config = ConfigDict(extra="forbid")

    items: list[ItemCalculation] = Field(min_length=1)
    offset_cents: int = Field(ge=0, strict=True)
    deductible_cents: int = Field(ge=0, strict=True)
    benefit_cap_cents: int = Field(ge=0, strict=True)
    payout_cents: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def check_total(self) -> Self:
        """Check the payout against items, adjustments and benefit cap."""
        eligible = sum(item.eligible_cents for item in self.items)
        total = min(
            max(eligible - self.offset_cents - self.deductible_cents, 0),
            self.benefit_cap_cents,
        )
        if total != self.payout_cents:
            raise ValueError("Calculation does not reconcile to the payout")
        return self


class Decision(BaseModel):
    """A structured claim decision."""

    model_config = ConfigDict(extra="forbid")

    outcome: Literal["approve", "decline", "refer"]
    payout_cents: int = Field(ge=0, strict=True)
    calculation: Calculation | None
    reason: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    policy_sections: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        """Check the payout and calculation against the decision."""
        if self.outcome == "approve":
            if (
                self.calculation is None
                or self.calculation.payout_cents != self.payout_cents
            ):
                raise ValueError("Approval requires a matching itemized calculation")
        elif self.payout_cents != 0 or self.calculation is not None:
            raise ValueError("Declines and referrals cannot include a payout")
        if any(not section.strip() for section in self.policy_sections):
            raise ValueError("Policy references cannot be blank")
        sentences = re.findall(r"[.!?](?=\s|$)", self.explanation.strip())
        if len(sentences) not in (2, 3):
            raise ValueError("Explanation must contain two or three sentences")
        return self


class PaymentRequest(BaseModel):
    """An exact simulated payment amount in cents."""

    model_config = ConfigDict(extra="forbid")

    amount_cents: int = Field(ge=0, strict=True)


class SignOffRequest(BaseModel):
    """A pilot handler selection for sign-off."""

    model_config = ConfigDict(extra="forbid")

    handler_id: str = Field(min_length=1)


class DecisionRequest(BaseModel):
    """A claim decision associated with its current run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    decision: Decision


class FailureRequest(BaseModel):
    """A safe failure code associated with the current run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    error_code: Literal[
        "agent_error",
        "timeout",
        "model_invocation",
        "agent_execution",
        "graph_tool_execution",
        "execution_limit",
        "structured_output_validation",
        "backend_decision_submission",
    ]


class AgentEvent(BaseModel):
    """A sanitized event for an allowlisted agent tool."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1)
    kind: Literal["tool_start", "tool_result"]
    operation: Literal["read_claim", "read_policy_wording"]
    status: Literal["started", "ok", "error"]

    @model_validator(mode="after")
    def check_status(self) -> Self:
        """Check that the event status matches its kind."""
        if (self.kind == "tool_start") != (self.status == "started"):
            raise ValueError("Invalid tool event status")
        return self
