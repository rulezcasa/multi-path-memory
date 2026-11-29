'''
Schemas for registering agents
'''

from typing import Literal
from pydantic import BaseModel, Field
from uuid import uuid4


class NumericPreference(BaseModel):
    type: Literal["numeric"] = "numeric"  # preference type = numeric
    issue: str # Topic of negotation from task definition, e.g. "budget"
    weight: float # Preference given to this issue (0-1) 
    ideal: float | str  # number or expression, e.g. "issue * "
    limit: float | str  # walk-away point, e.g. "issue * 2"


class OptionsPreference(BaseModel):
    type: Literal["options"] = "options" # preference type = options
    issue: str # Topic of negotation from task definition, e.g. "delivery"
    weight: float  # Preference given to this issue (0-1)
    values: dict[str, float]  # issue choices mapped to scores, e.g. "4 weeks: 1.0", "8 weeks: 0.6" 
    unacceptable: list[str] = [] # walk away option, e.g. "12 weeks"


Preference = NumericPreference | OptionsPreference  


class Agent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex) # Id auto gen at instanace creation
    name: str   # Agent name
    role: str  # Agent role e.g. budget negotiator
    goals: str = "" # Agent goals e.g. negotiate the budget to minimum possible
    instructions: str = "" # Specific instructions
    preferences: list[Preference] 
