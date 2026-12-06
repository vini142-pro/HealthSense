"""FastAPI entrypoint for AI Health Triage & Symptom Understanding Assistant."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db.database import init_db
from app.routers import (
    appointments,
    auth,
    contacts,
    doctors,
    emergency,
    evals,
    feedback,
    health,
    privacy,
    profiles,
    summary,
    timeline,
    triage,
    voice,
)
from app.utils.logging import get_logger

settings = get_settings()
logger = get_logger("healthsense.app", settings.log_level)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables on startup."""
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return clean validation error messages without echoing raw input payloads."""
    errors = [{"field": ".".join(str(loc) for loc in err["loc"]), "message": err["msg"]} for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "Validation error", "errors": errors})


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    """Consistent JSON error envelope."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(triage.router)
app.include_router(summary.router)
app.include_router(timeline.router)
app.include_router(profiles.router)
app.include_router(contacts.router)
app.include_router(doctors.router)
app.include_router(appointments.router)
app.include_router(emergency.router)
app.include_router(privacy.router)
app.include_router(voice.router)
app.include_router(evals.router)
app.include_router(feedback.router)
