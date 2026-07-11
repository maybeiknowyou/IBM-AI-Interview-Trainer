"""
Interview Trainer Agent - FastAPI Application
Application factory with CORS, lifespan events, exception handling, and router mounting.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import traceback

from backend.config import get_settings, ensure_directories
from backend.database import init_db
from backend.routes import router
from backend.services.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events — startup and shutdown."""
    logger.info("=" * 60)
    logger.info(f"  Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info("=" * 60)

    # Startup: ensure directories exist and initialise the database
    try:
        ensure_directories()
        logger.info("Directory structure verified")
    except Exception as exc:
        logger.error(f"Failed to create directories: {exc}")

    try:
        init_db()
        logger.info("Database initialised successfully")
    except Exception as exc:
        logger.error(f"Database initialisation failed: {exc}")

    logger.info(f"  Model: {settings.GRANITE_MODEL_ID}")
    logger.info(f"  Watsonx URL: {settings.WATSONX_URL}")
    logger.info(f"  Backend: http://{settings.BACKEND_HOST}:{settings.BACKEND_PORT}")
    logger.info("=" * 60)

    yield  # ← application runs while suspended here

    # Shutdown
    logger.info("Shutting down Interview Trainer Agent…")
    logger.info("Cleanup complete. Goodbye!")


# ─── Application Instance ────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "AI-powered interview preparation platform using IBM Granite. "
        "Upload your resume, practice with tailored questions, and receive "
        "detailed performance feedback."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# ─── CORS Middleware ──────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Global Exception Handler ────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all for unhandled exceptions so the client always gets JSON."""
    logger.error(f"Unhandled exception on {request.method} {request.url.path}: {exc}")
    logger.debug(traceback.format_exc())
    return JSONResponse(
        status_code=500,
        content={
            "detail": str(exc),
            "type": type(exc).__name__,
            "path": str(request.url.path),
        },
    )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    """Custom 404 handler."""
    return JSONResponse(
        status_code=404,
        content={
            "detail": "The requested resource was not found.",
            "path": str(request.url.path),
        },
    )


@app.exception_handler(422)
async def validation_error_handler(request: Request, exc):
    """Custom 422 handler for cleaner validation error messages."""
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Request validation error. Please check your request body and parameters.",
            "errors": str(exc),
            "path": str(request.url.path),
        },
    )


# ─── Mount Router ─────────────────────────────

app.include_router(router)


# ─── Root & Health Endpoints ──────────────────

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
        "api": "/api",
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for monitoring and load balancers."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "model": settings.GRANITE_MODEL_ID,
    }
