from pydantic import BaseModel

from src.schemas.agents import Preference


class Persona(BaseModel):
    name: str
    scenario_type: str
    role: str
    personality: str = ""
    style: str = ""
    hidden_goals: str = ""
    instructions: str = ""
    preferences: list[Preference]
