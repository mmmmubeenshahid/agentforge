"""
AgentForge FastAPI application.

Entrypoint for the backend server with lifespan management,
CORS configuration, middleware, and route registration.
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import get_settings
from backend.database import get_database, close_database
from backend.middleware.logging import RequestLoggingMiddleware, RateLimitMiddleware
from backend.routes import agents_router, runs_router, tools_router, memory_router


def _configure_logging():
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.logging.level, logging.INFO),
        format=settings.logging.format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(settings.logging.file, mode="a"),
        ],
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    _configure_logging()
    logger = logging.getLogger("agentforge")
    logger.info("Starting AgentForge server...")

    # Initialize database
    db = await get_database()
    logger.info("Database initialized")

    # Seed agents from config
    settings = get_settings()
    for agent_id, agent_def in settings.agent_definitions.items():
        existing = await db.get_agent(agent_id)
        if not existing:
            await db.create_agent(
                name=agent_def.name or agent_id,
                system_prompt=agent_def.system_prompt,
                provider=agent_def.provider,
                model=agent_def.model,
                tools=agent_def.tools,
                max_steps=agent_def.max_steps,
                temperature=agent_def.temperature,
            )
            logger.info(f"Seeded agent from config: {agent_id}")

    yield

    # Shutdown
    logger.info("Shutting down AgentForge server...")
    await close_database()


def create_app() -> FastAPI:
    """Application factory."""
    settings = get_settings()

    app = FastAPI(
        title="AgentForge",
        description="Multi-agent orchestration framework with tools, memory, and real-time monitoring",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.server.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Custom middleware
    app.add_middleware(RequestLoggingMiddleware)
    if not settings.server.debug:
        app.add_middleware(RateLimitMiddleware, max_requests=100, window_seconds=60)

    # Routes
    app.include_router(agents_router)
    app.include_router(runs_router)
    app.include_router(tools_router)
    app.include_router(memory_router)

    # Health check
    @app.get("/health")
    async def health():
        db = await get_database()
        stats = await db.get_stats()
        return {
            "status": "healthy",
            "version": "0.1.0",
            "stats": stats,
        }

    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger = logging.getLogger("agentforge")
        logger.error(f"Unhandled exception on {request.url}: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    return app


app = create_app()
