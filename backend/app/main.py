from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analysis, health, presentations
from app.config import get_settings
from app.models.gemini import create_gemini
from app.services.analysis_runs import AnalysisRunner
from app.services.presentations import shutdown


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.analysis = AnalysisRunner(get_settings(), create_gemini)
    yield
    await app.state.analysis.shutdown()
    shutdown()


app = FastAPI(title="PitchPilot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(presentations.router)
app.include_router(analysis.router)
