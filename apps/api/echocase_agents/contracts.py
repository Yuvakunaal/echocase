"""The forms agents must fill in. Unknown or missing fields are refused."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["investigator", "policy_analyst", "challenger", "learning_agent"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Handoff(Strict):
    """What every step passes to the next (section 07). No field has a default."""

    schema_version: Literal["1"]
    case_id: str
    run_id: str
    role: Role
    evidence_refs: list[str]
    policy_version: int
    status: Literal["ok", "uncertain"]
    next_action: Literal["CONTINUE", "HUMAN_REVIEW", "STOP"]


def validate_handoff(data: dict, known_ids: set[str]) -> Handoff:
    handoff = Handoff.model_validate(data)
    if unknown := sorted(set(handoff.evidence_refs) - known_ids):
        raise ValueError(f"Unknown evidence IDs: {unknown}")
    return handoff


class Mistake(StrEnum):
    ORDER_STATUS_USED_FOR_ITEM = "ORDER_STATUS_USED_FOR_ITEM"
    REFUND_IGNORED = "REFUND_IGNORED"
    IN_TRANSIT_TREATED_AS_DELIVERED = "IN_TRANSIT_TREATED_AS_DELIVERED"
    NONE = "NONE"
    UNCERTAIN = "UNCERTAIN"


class Investigation(Strict):
    mistake: Mistake
    evidence_ids: list[str] = Field(min_length=1)
    missing_facts: list[str]
    explanation: str
    uncertain: bool


class PolicyReading(Strict):
    policy_id: str
    policy_version: int
    clauses: list[int]
    conflicts: list[str]
    evidence_ids: list[str] = Field(min_length=1)


class Exclusion(StrEnum):
    OPEN_REPLACEMENT = "OPEN_REPLACEMENT"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    PREVIOUS_SETTLEMENT = "PREVIOUS_SETTLEMENT"
    PENDING_REFUND = "PENDING_REFUND"


class LessonDraft(Strict):
    """A proposed lesson. It has no approval field, so an agent cannot approve it."""

    title: str
    rule: str
    applies_to_policy: str
    requires_multiple_parcels: bool
    exclusions: list[Exclusion]
    expires_after_days: int = Field(ge=1, le=365)
    evidence_ids: list[str] = Field(min_length=1)
