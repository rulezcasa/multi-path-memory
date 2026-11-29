'''
Schemas for Langraph state and episodes
'''

import operator
from typing import Annotated, Literal, TypedDict
from pydantic import BaseModel, Field, model_validator
from src.schemas.agents import Agent
from src.schemas.personas import Persona
from src.schemas.task import Task


Terms = dict[str, float | str] # Issues and their values per discussion round


Phase = Literal["warmup", "negotiation"]


class Turn(BaseModel):
    phase: Phase  # Warmup = talk only, before deliberation; negotiation = after the agent chooses a path
    round: int = Field(ge=1)  # Round number within its phase, starting at 1
    speaker: Literal["agent", "counterpart"]
    action: Literal["offer", "message", "accept", "walk_away"] # Broad set of actions
    message: str  # What was said, visible to both sides
    offer: Terms | None = None  # If offer, what was the offer

    @model_validator(mode="after")
    def check_action(self):
        if self.phase == "warmup" and self.action != "message":
            raise ValueError("only messages are allowed during warmup")
        if (self.action == "offer") != (self.offer is not None):
            raise ValueError("offer must be set if and only if action == 'offer'")
        return self


# Agents interpretation of the counterpart
class InferredConditions(BaseModel):
    summary: str  # e.g. "rep seems under quota pressure, keen to close this month"
    attributes: dict[str, str] = {}  # e.g. {"urgency": "high", "price_flexibility": "medium"}
    confidence: float = Field(ge=0, le=1)  # How sure the agent is about this read (0-1)


# Agent's forecast on the outcome if it takes a particular path
class Prediction(BaseModel):
    p_deal: float = Field(ge=0, le=1)  # Probability a deal is reached
    expected_terms: Terms  # Expected final terms if a deal happens
    expected_rounds: int = Field(ge=1)  # Expected rounds until the episode ends



# Possible paths generated based on initial interactions
class CandidatePath(BaseModel):
    id: str  # Short id, e.g. "aggressive_anchor"
    strategy: str  # What the agent would do on this path
    works_when: str  # Conditions under which this path is expected to work
    tradeoffs: str  # What this path gives up
    prediction: Prediction
    evidence: Literal["executed", "proposed", "inferred", "branched"] = "proposed"


# Path choice and reason
class Decision(BaseModel):
    chosen_path_id: str  # Must match a CandidatePath.id
    reason: str  # Why this path over the others


# Observed final outcome
class Outcome(BaseModel):
    status: Literal["deal", "walk_away", "max_rounds"]
    final_terms: Terms | None = None  # Set only when status == "deal"
    rounds: int  # Rounds actually played
    ended_by: Literal["agent", "counterpart", "limit"]


# Langraph episode state
class EpisodeState(TypedDict):
    # Run settings, logged for replay
    episode_id: str
    seed: int

    # Loaded definitions (read-only)
    agent: Agent
    task: Task
    persona: Persona  # Protected: only the counterpart node may read this

    # Observed
    phase: Phase
    round: int  # Current round within the current phase
    transcript: Annotated[list[Turn], operator.add]  # Nodes return new turns; they are appended
    outcome: Outcome | None

    # Agent's own reasoning (inferred / predicted)
    inferred_conditions: InferredConditions | None
    memories: list[dict]  # Retrieved decision records; typed once the memory store exists
    candidate_paths: list[CandidatePath]
    decision: Decision | None

