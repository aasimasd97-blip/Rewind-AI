"""FastAPI application entry point for Rewind AI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import investigations, memory, projects, recovery, system
from app.config import get_settings
from app.database.session import init_db
from app.engines.sandbox import DockerSandboxBackend
from app.llm.groq_client import GroqClientService
from app.orchestration.workflow import WorkflowOrchestrator


logger = logging.getLogger("rewind_ai")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    _ = settings.runtime_path
    _ = settings.projects_dir
    _ = settings.workspaces_dir
    _ = settings.backups_dir
    init_db()

    docker_status = DockerSandboxBackend().try_start_docker_desktop_bounded(max_wait_seconds=6)
    logger.info("Docker preflight: %s", docker_status.message)

    groq_status = GroqClientService().get_status()
    logger.info("Groq preflight: %s", groq_status.status_message)

    orchestrator = WorkflowOrchestrator()
    resumed = orchestrator.recover_interrupted_sessions()
    if resumed:
        logger.info("Recovered %d interrupted investigation session(s).", resumed)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Rewind AI API",
        description="Intelligent Software Failure Investigation and Verified Recovery System",
        version=__version__,
        lifespan=lifespan,
    )

    allowed_origins = [
        settings.rewind_frontend_origin,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(dict.fromkeys(allowed_origins)),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-Requested-With"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "error_type": type(exc).__name__},
        )

    app.include_router(projects.router)
    app.include_router(investigations.router)
    app.include_router(recovery.router)
    app.include_router(memory.router)
    app.include_router(system.router)

    @app.get("/")
    def root():
        return {
            "name": "Rewind AI",
            "version": __version__,
            "docs": "/docs",
            "health": "/api/system/health",
        }

    return app


app = create_app()
