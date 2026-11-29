'''
Modelling as graph using langraph.

    setup ──► agent_turn ──► counterpart_turn ──► check_end ──┐
                  ▲                                           │ continue
                  └───────────────────────────────────────────┘
                                                              │ deal / walk-away / max rounds
                                                              ▼
                                                            score

agent_turn runs the decision loop as a subgraph:

    observe ──► is_decision_point? ──yes──► infer ──► retrieve ──► deliberate ──► choose ──► act
                        └──no─────────────────────────────────────────────────────────────────┘

'''

import operator
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from src.schemas.agents import Agent
from src.schemas.state import (
    CandidatePath,
    Decision,
    EpisodeState,
    InferredConditions,
    Outcome,
    Phase,
    Turn,
)
from src.schemas.task import Task

# State used by agent built from episodic state
class AgentView(TypedDict):
    task: Task
    phase: Phase
    round: int
    transcript: Annotated[list[Turn], operator.add]
    agent: Agent
    inferred_conditions: InferredConditions | None
    memories: list[dict]
    candidate_paths: list[CandidatePath]
    decision: Decision | None


# State used by counterpart built from episodic state
class CounterpartView(TypedDict):
    task: Task
    phase: Phase
    round: int
    transcript: list[Turn]
    persona: object  
    seed: int


# ---------------------------------------------------------------------------
# Agent subgraph: the decision loop
# ---------------------------------------------------------------------------

# Nothing to derive yet; infer reads the transcript directly.
def observe(view: AgentView) -> dict:
    return {}


def is_decision_point(view: AgentView) -> Literal["infer", "act"]:
    if view["phase"] == "negotiation" and view["decision"] is None:
        return "infer" # Points to infer node
    return "act" # Points to act node


def infer(view: AgentView) -> dict:
    # LLM, structured output -> InferredConditions. Reads transcript + task only.
    raise NotImplementedError("infer: LLM call not wired yet")

# TODO: memory store not built yet; an empty store returns nothing.
def retrieve(view: AgentView) -> dict:
    return {"memories": []}


def deliberate(view: AgentView) -> dict:
    # LLM, strict schema -> 2-4 CandidatePaths, each with a scoreable Prediction.
    raise NotImplementedError("deliberate: LLM call not wired yet")


def choose(view: AgentView) -> dict:
    # Must return a Decision and mark the chosen path's evidence as "executed".
    raise NotImplementedError("choose: selection rule not decided yet")


def act(view: AgentView) -> dict:
    # LLM -> one Turn following the chosen strategy (or a message during warmup).
    # Returns {"transcript": [turn]}.
    raise NotImplementedError("act: LLM call not wired yet")


def build_agent_graph():
    g = StateGraph(AgentView) # State subgraph sees

    # Nodes
    g.add_node("observe", observe)
    g.add_node("infer", infer)
    g.add_node("retrieve", retrieve)
    g.add_node("deliberate", deliberate)
    g.add_node("choose", choose)
    g.add_node("act", act)

    # Edges
    g.add_edge(START, "observe")
    g.add_conditional_edges("observe", is_decision_point, ["infer", "act"])
    g.add_edge("infer", "retrieve")
    g.add_edge("retrieve", "deliberate")
    g.add_edge("deliberate", "choose")
    g.add_edge("choose", "act")
    g.add_edge("act", END)
    return g.compile()


_agent_graph = build_agent_graph()


# ---------------------------------------------------------------------------
# Parent graph
# ---------------------------------------------------------------------------

# Definitions and run settings are passed in at invoke time; this sets the clock.
def setup(state: EpisodeState) -> dict:
    phase: Phase = "warmup" if state["task"].warmup_rounds > 0 else "negotiation"
    return {
        "phase": phase,
        "round": 1,
        "outcome": None,
        "inferred_conditions": None,
        "memories": [],
        "candidate_paths": [],
        "decision": None,
    }


def agent_turn(state: EpisodeState) -> dict:
    view: AgentView = {
        "task": state["task"],
        "phase": state["phase"],
        "round": state["round"],
        "transcript": state["transcript"],
        "agent": state["agent"],
        "inferred_conditions": state["inferred_conditions"],
        "memories": state["memories"],
        "candidate_paths": state["candidate_paths"],
        "decision": state["decision"],
    }
    result = _agent_graph.invoke(view)
    new_turns = result["transcript"][len(state["transcript"]):]     # Only the new turns: the parent's transcript reducer appends.
    # Write the agent's reasoning back so the decision persists across rounds.
    return {
        "transcript": new_turns,
        "inferred_conditions": result["inferred_conditions"],
        "memories": result["memories"], 
        "candidate_paths": result["candidate_paths"],
        "decision": result["decision"],
    }


def counterpart_turn(state: EpisodeState) -> dict:
    view: CounterpartView = {
        "task": state["task"],
        "phase": state["phase"],
        "round": state["round"],
        "transcript": state["transcript"],
        "persona": state["persona"],
        "seed": state["seed"],
    }
    # Simulator: LLM proposes a Turn, code enforces hard limits (never accept past
    # the walk-away point). Returns {"transcript": [turn]}.
    raise NotImplementedError("counterpart_turn: simulator not built yet")


# Looks up the final offer made
def _last_offer_by(transcript: list[Turn], speaker: str) -> dict | None:
    for turn in reversed(transcript):
        if turn.speaker == speaker and turn.action == "offer":
            return turn.offer
    return None


# Checks if negotation ended or max conditions reached
def check_end(state: EpisodeState) -> dict:
    last = state["transcript"][-1]
    rounds = state["round"]

    # If someone accepted
    if last.action == "accept":
        other = "counterpart" if last.speaker == "agent" else "agent"
        terms = _last_offer_by(state["transcript"], other)
        return {"outcome": Outcome(status="deal", final_terms=terms, rounds=rounds, ended_by=last.speaker)}
    
    # If someone walked away
    if last.action == "walk_away":
        return {"outcome": Outcome(status="walk_away", rounds=rounds, ended_by=last.speaker)}

    # Warm up move forward or switch to negotation
    if state["phase"] == "warmup":
        if rounds >= state["task"].warmup_rounds:
            return {"phase": "negotiation", "round": 1} # Rounter resets to 1
        return {"round": rounds + 1}

    # If max rounds reached
    if rounds >= state["task"].max_rounds:
        return {"outcome": Outcome(status="max_rounds", rounds=rounds, ended_by="limit")}
    return {"round": rounds + 1}


def score(state: EpisodeState) -> dict:
    # Deterministic scorer (outside the graph); the decision record is written after this (D4).
    raise NotImplementedError("score: scorer not built yet")


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

# If accept or walk_away, skip to check_end directly without counterpart reply
def after_agent(state: EpisodeState) -> Literal["counterpart_turn", "check_end"]:
    if state["transcript"][-1].action in ("accept", "walk_away"):
        return "check_end"
    return "counterpart_turn"


# IF outcome, move to score otherwise route it back to agent_turn (conversation)
def after_check(state: EpisodeState) -> Literal["agent_turn", "score"]:
    return "score" if state["outcome"] is not None else "agent_turn"


def build_episode_graph(checkpointer=None): # For phase 2 : checkpointer passes a snapshot of episode state to try other paths.
    g = StateGraph(EpisodeState)

    # Nodes
    g.add_node("setup", setup)
    g.add_node("agent_turn", agent_turn)
    g.add_node("counterpart_turn", counterpart_turn)
    g.add_node("check_end", check_end)
    g.add_node("score", score)

    # Edges
    g.add_edge(START, "setup")
    g.add_edge("setup", "agent_turn")
    g.add_conditional_edges("agent_turn", after_agent, ["counterpart_turn", "check_end"])
    g.add_edge("counterpart_turn", "check_end")
    g.add_conditional_edges("check_end", after_check, ["agent_turn", "score"])
    g.add_edge("score", END)
    return g.compile(checkpointer=checkpointer)


def recursion_limit(task: Task) -> int:
    # LangGraph's default limit (25 steps) is too low for a full episode:
    # 3 steps per round (agent, counterpart, check_end) plus setup and score.
    return 3 * (task.warmup_rounds + task.max_rounds) + 5

