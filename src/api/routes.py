'''
API endpoints
'''

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from src.api.errors import NotFound  # noqa: F401  (for GET/PUT/DELETE)
from src.db.connection import pool
from src.schemas.agents import Agent
from src.schemas.task import Task

router = APIRouter()


# Sanity checks
@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/db")
async def health_db():
    try:
        async with pool.connection(timeout=5) as conn:
            await conn.execute("SELECT 1")
    except Exception as exc:
        return JSONResponse(
            status_code=503, content={"status": "error", "detail": str(exc)}
        )
    return {"status": "ok"}


# Agents
@router.post("/v1/agent", status_code=201)
async def create_agent(agent : Agent):
    async with pool.connection(timeout=5) as conn:
        await conn.execute(
            """
            INSERT INTO agents (id, name, role, goals, instructions, preferences)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                agent.id,
                agent.name,
                agent.role,
                agent.goals,
                agent.instructions,
                Jsonb([p.model_dump() for p in agent.preferences]),
            ),
        )
    return agent


# Tasks
@router.post("/v1/task", status_code=201)
async def create_task(task: Task):
    async with pool.connection(timeout=5) as conn:
        await conn.execute(
            """
            INSERT INTO tasks (id, name, description, issues, warmup_rounds, max_rounds)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                task.id,
                task.name,
                task.description,
                Jsonb([i.model_dump() for i in task.issues]),
                task.warmup_rounds,
                task.max_rounds,
            ),
        )
    return task
