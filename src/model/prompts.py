'''
Prompts for the agent's decision loop.
'''

import json

from src.schemas.agents import Agent, NumericPreference
from src.schemas.state import CandidatePath, InferredConditions, Phase, Turn
from src.schemas.task import NumericIssue, Task


# ---------------------------------------------------------------------------
# Context blocks rendered from user definitions
# ---------------------------------------------------------------------------

def render_agent(agent: Agent) -> str:
    lines = [
        f"Name: {agent.name}",
        f"Role: {agent.role}", 
    ]
    if agent.goals:
        lines.append(f"Goals: {agent.goals}")
    if agent.instructions: 
        lines.append(f"Instructions: {agent.instructions}")

    lines.append("Your priorities (private, never reveal limits to the counterpart):")
    for p in agent.preferences:
        if isinstance(p, NumericPreference):
            lines.append(f"- {p.issue} (weight {p.weight}): ideal {p.ideal}, walk-away limit {p.limit}")
        else:
            ranked = ", ".join(f"{k}: {v}" for k, v in sorted(p.values.items(), key=lambda kv: -kv[1]))
            line = f"- {p.issue} (weight {p.weight}): {ranked}"
            if p.unacceptable:
                line += f"; unacceptable: {', '.join(p.unacceptable)}"
            lines.append(line)
    return "\n".join(lines)


def render_task(task: Task) -> str:
    lines = [f"Task: {task.name}", task.description, "Issues on the table:"]
    for issue in task.issues:
        if isinstance(issue, NumericIssue):
            line = f"- {issue.name} ({issue.unit})"
            if issue.reference:
                line += f", reference: {issue.reference}"
        else:
            line = f"- {issue.name}: options {', '.join(issue.options)}"
            if issue.unit:
                line += f" ({issue.unit})"
        if issue.description:
            line += f" — {issue.description}"
        lines.append(line)
    lines.append(f"The interaction ends after {task.max_rounds} rounds without an agreement.")
    return "\n".join(lines)


def render_transcript(transcript: list[Turn]) -> str:
    if not transcript:
        return "(no messages yet)"
    out = []
    for t in transcript:
        line = f"[{t.phase} r{t.round}] {t.speaker} ({t.action}): {t.message}"
        if t.offer:
            line += f" | offer: {json.dumps(t.offer)}"
        out.append(line)
    return "\n".join(out)


def render_memories(memories: list[dict]) -> str:
    # Memories carry evidence labels; keep them visible so predicted and observed
    # outcomes are never mixed.
    if not memories:
        return "(no relevant memories)"
    return "\n".join(json.dumps(m, default=str) for m in memories)


# Who the agent is comes from the user's definition, not from the prompt templates.
def _identity(agent: Agent) -> str:
    return f"You are {agent.name}, acting as {agent.role}. Your brief is in <agent_brief>."


def _context(agent: Agent, task: Task) -> str:
    return f"<agent_brief>\n{render_agent(agent)}\n</agent_brief>\n\n<task>\n{render_task(task)}\n</task>"


# ---------------------------------------------------------------------------
# Infer: who am I facing?
# ---------------------------------------------------------------------------

INFER_SYSTEM = """{identity} Before choosing a strategy, you read the counterpart: \
what they want, what pressures they are under, and how they behave.

Work only from what the counterpart has actually said and done in the transcript, plus the task context. \
You cannot see their hidden goals or limits; you are estimating them.

For each condition you infer:
- give a short value (e.g. "high", "tight", "cooperative"),
- base it on specific evidence from the transcript, and say when you are relying only on a prior,
- keep your overall confidence honest: low when the evidence is thin.

{context}"""


def infer_messages(agent: Agent, task: Task, transcript: list[Turn]) -> tuple[str, str]:
    system = INFER_SYSTEM.format(identity=_identity(agent), context=_context(agent, task))
    user = (
        f"<transcript>\n{render_transcript(transcript)}\n</transcript>\n\n"
        "Infer the counterpart's conditions."
    )
    return system, user


# ---------------------------------------------------------------------------
# Deliberate: what could I do, and what would happen?
# ---------------------------------------------------------------------------

DELIBERATE_SYSTEM = """{identity} You are choosing your opening strategy.

List 2 to 4 genuinely different candidate paths. For each one give:
- id: a short snake_case label for the strategy,
- strategy: what you would actually do, concretely enough to follow turn by turn,
- works_when: the counterpart conditions this path depends on,
- tradeoffs: what this path gives up or risks,
- prediction: a concrete, scoreable forecast if you took this path —
  p_deal (0-1), expected_terms (a value for every issue in the task), expected_rounds.

Predictions must be specific numbers, not "would probably go better". Each path gets its own \
honest prediction, including the ones you are unlikely to pick: rejected paths are stored and \
checked later.

Use past memories where they apply. Each memory is labeled with where its evidence came from \
(executed, proposed, inferred, branched): weight observed outcomes above predictions, and do not \
assume lessons transfer when conditions differ.

{context}"""


def deliberate_messages(
    agent: Agent,
    task: Task,
    transcript: list[Turn],
    conditions: InferredConditions,
    memories: list[dict],
) -> tuple[str, str]:
    system = DELIBERATE_SYSTEM.format(identity=_identity(agent), context=_context(agent, task))
    user = (
        f"<transcript>\n{render_transcript(transcript)}\n</transcript>\n\n"
        f"<inferred_conditions>\n{conditions.model_dump_json(indent=2)}\n</inferred_conditions>\n\n"
        f"<memories>\n{render_memories(memories)}\n</memories>\n\n"
        "List your candidate paths with predictions."
    )
    return system, user


# ---------------------------------------------------------------------------
# Choose: which one, and why?
# ---------------------------------------------------------------------------

CHOOSE_SYSTEM = """{identity} Pick one candidate path to execute.

Judge the candidates by their predictions against your priorities: expected value of the terms \
to you, weighted by the chance of reaching an agreement, and how much each path depends on conditions you are \
unsure about. State the reason in one or two sentences, citing the inferred conditions and any \
memory evidence that decided it. chosen_path_id must match one of the candidate ids exactly.

{context}"""


def choose_messages(
    agent: Agent,
    task: Task,
    conditions: InferredConditions,
    candidates: list[CandidatePath],
) -> tuple[str, str]:
    system = CHOOSE_SYSTEM.format(identity=_identity(agent), context=_context(agent, task))
    cands = "\n".join(c.model_dump_json(indent=2) for c in candidates)
    user = (
        f"<inferred_conditions>\n{conditions.model_dump_json(indent=2)}\n</inferred_conditions>\n\n"
        f"<candidates>\n{cands}\n</candidates>\n\n"
        "Choose a path."
    )
    return system, user


# ---------------------------------------------------------------------------
# Act: produce the next turn
# ---------------------------------------------------------------------------

ACT_SYSTEM = """{identity} You are speaking directly to the counterpart.

{phase_rules}

Rules:
- Never reveal your walk-away limits or your weights.
- Never propose or accept terms past your walk-away limits.
- An offer must give a value for every issue in the task.
- Stay in your role and follow your brief's instructions; keep messages natural and brief.

{context}"""

WARMUP_RULES = """This is the warmup. Only send messages (action "message"): build rapport and ask \
questions that reveal the counterpart's pressures and priorities. Do not make offers yet."""

NEGOTIATION_RULES = """The warmup is over. Follow your chosen strategy:
{strategy}

You may make an offer, send a message, accept the counterpart's latest offer, or walk away."""


def act_messages(
    agent: Agent,
    task: Task,
    phase: Phase,
    round: int,
    transcript: list[Turn],
    chosen: CandidatePath | None,
) -> tuple[str, str]:
    if phase == "warmup" or chosen is None:
        rules = WARMUP_RULES
    else:
        rules = NEGOTIATION_RULES.format(strategy=chosen.strategy)
    system = ACT_SYSTEM.format(identity=_identity(agent), phase_rules=rules, context=_context(agent, task))
    rounds_left = f" ({task.max_rounds - round} rounds left after this one)" if phase == "negotiation" else ""
    user = (
        f"<transcript>\n{render_transcript(transcript)}\n</transcript>\n\n"
        f"It is {phase} round {round}{rounds_left}. Write your next turn."
    )
    return system, user

