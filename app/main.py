from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import create_db_and_tables
from app.routers import chat, tasks, weather


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title="Focus AI API", lifespan=lifespan)
app.include_router(weather.router)
app.include_router(tasks.router)
app.include_router(chat.router)


@app.get("/health")
def health():
    return {"status": "ok"}
