"""LENA FastAPI application: routers, quiz graph and MongoDB indexes."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.adaptive_quiz.graph import build_adaptive_quiz_graph
from app.adaptive_quiz.services import question_bank, result_service
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.courses import router as courses_router
from app.api.documents import router as documents_router
from app.api.question_review import router as question_review_router
from app.api.quiz import router as quiz_router
from app.api.students import router as students_router
from app.api.tutor import router as tutor_router
from app.mongodb import create_checkpoint_saver


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    checkpoint_client, checkpointer = await asyncio.to_thread(create_checkpoint_saver)
    await question_bank.ensure_indexes()
    await result_service.ensure_indexes()
    try:
        app.state.quiz_graph = build_adaptive_quiz_graph(checkpointer)
        yield
    finally:
        await asyncio.to_thread(checkpoint_client.close)


app = FastAPI(title="LENA", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(courses_router)
app.include_router(documents_router)
app.include_router(question_review_router)
app.include_router(analytics_router)
app.include_router(students_router)
app.include_router(quiz_router)
app.include_router(tutor_router)


@app.get("/")
def root():
    return {"message": "Welcome to LENA"}


@app.get("/health")
def health():
    return {"status": "ok"}
