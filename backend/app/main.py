"""LENA FastAPI application: routers, quiz graph and MongoDB indexes."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.adaptive_quiz.graph import build_adaptive_quiz_graph
from app.adaptive_quiz.services import bkt_service, question_bank, result_service
from app.api import analytics, auth, courses, documents, question_review, quiz, students, tutor
from app.mongodb import create_checkpoint_saver


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create the MongoDB indexes and the quiz graph, and close its client on shutdown."""
    checkpoint_client, checkpointer = await asyncio.to_thread(create_checkpoint_saver)
    try:
        for service in (bkt_service, question_bank, result_service):
            await service.ensure_indexes()
        app.state.quiz_graph = build_adaptive_quiz_graph(checkpointer)
        yield
    finally:
        await asyncio.to_thread(checkpoint_client.close)


app = FastAPI(title="LENA", lifespan=lifespan)
for module in (auth, courses, documents, question_review, analytics, students, quiz, tutor):
    app.include_router(module.router)


@app.get("/")
def root() -> dict[str, str]:
    """Return a welcome message."""
    return {"message": "Welcome to LENA"}


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the server is up."""
    return {"status": "ok"}
