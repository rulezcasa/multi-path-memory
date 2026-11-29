from contextlib import asynccontextmanager
from fastapi import FastAPI
from src.api.errors import register_exception_handlers
from src.api.routes import router
from src.db.connection import close_pool, open_pool

@asynccontextmanager
async def lifespan(app):
    await open_pool()
    yield
    await close_pool()

app = FastAPI(title="Multi-Path Memory", lifespan=lifespan)
register_exception_handlers(app)
app.include_router(router)
