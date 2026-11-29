'''
Schemas for registering tasks
'''

from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, Field


class NumericIssue(BaseModel):
    type: Literal["numeric"] = "numeric" # Issue type = numeric e.g. budget
    name: str # Issue name
    unit: str # Issue unit, e.g. weeks, years, %
    description: str = "" # Issue description
    reference: dict[str, float] = {}  # e.g. {"budget": 45}


class OptionsIssue(BaseModel):
    type: Literal["options"] = "options" # Issue type = options e.g. delivery
    name: str # Issue name
    options: list[str]
    unit: str = "" # Issue unit, e.g. weeks, years, %
    description: str = "" # Issue description


class Task(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex) # Id auto gen at instanace creation
    name: str # Task name
    description: str # Task description
    issues: list[NumericIssue | OptionsIssue]
    warmup_rounds: int = Field(default=2, ge=0) # Message-only rounds before the agent deliberates (not counted in max_rounds)
    max_rounds: int = 10 # Number of negotiation rounds after which the task ends (hard limit)
