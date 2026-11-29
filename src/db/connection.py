import os
from collections.abc import AsyncIterator

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/mpm"
)

pool = AsyncConnectionPool(DATABASE_URL, open=False) # Async connection pool


# Explicit functions to start and open pool used at FastAPI start and end.
async def open_pool() -> None: 
    await pool.open()


async def close_pool() -> None:
    await pool.close()


# Borrows a connection from the pool for oen request, usd by APIs
async def get_connection() -> AsyncIterator[AsyncConnection]:
    async with pool.connection() as conn:
        yield conn
