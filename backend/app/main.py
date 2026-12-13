import json
import logging
import os
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.db import SessionLocal
from app.errors import AppError
from app.models.enums import JobStatus, PlanStatus
from app.models.roster import RosterPlan, SolverJob


def _next_month(month: str) -> str:
    year, month_number = map(int, month.split("-"))
    if month_number == 12:
        return f"{year + 1:04d}-01"
    return f"{year:04d}-{month_number + 1:02d}"


def _start_next_month_generation() -> None:
    from app.services.month_guard import current_month
    from app.services.plan_service import enqueue_generation_job, execute_generation_job

    target_month = _next_month(current_month())
    with SessionLocal() as db:
        existing_plan = db.execute(
            select(RosterPlan).where(
                RosterPlan.month == target_month,
                RosterPlan.status != PlanStatus.ARCHIVED,
            )
        ).scalars().first()
        if existing_plan is not None:
            return

        job = db.execute(
            select(SolverJob)
            .where(
                SolverJob.month == target_month,
                SolverJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
            )
            .order_by(SolverJob.id.desc())
        ).scalars().first()
        if job is None:
            job = enqueue_generation_job(db, target_month, None, {}, "SYSTEM")
        job_id = job.id
        bind = db.get_bind()

    threading.Thread(
        target=execute_generation_job,
        args=(job_id, bind),
        name=f"startup-roster-{target_month}",
        daemon=True,
    ).start()


class JsonFormatter(logging.Formatter):
    """Structured JSON log formatter."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "ts": self.formatTime(record, self.datefmt),
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = record.request_id
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.seed_on_startup:
        try:
            from app.seed import seed_if_empty

            seed_if_empty()
            if not os.environ.get("PYTEST_CURRENT_TEST"):
                _start_next_month_generation()
        except Exception:
            logging.getLogger(__name__).exception("Startup seeding or plan preparation failed")
    from app.services.scheduler import shutdown_scheduler, start_scheduler

    start_scheduler()
    yield
    shutdown_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Smart Roster Management System",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": f"HTTP_{exc.status_code}",
                "message": str(exc.detail),
                "details": {},
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": {"errors": exc.errors()},
            },
        )

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    from app.routers import (
        assignments,
        brands,
        calendars,
        changes,
        employees,
        inbox,
        issues,
        leaves,
        plans,
        pods,
        processes,
        settings as settings_router,
    )

    api_prefix = "/api/v1"
    for r in (
        pods.router,
        employees.router,
        brands.router,
        processes.router,
        calendars.router,
        assignments.router,
        leaves.router,
        plans.router,
        issues.router,
        changes.router,
        inbox.router,
        settings_router.router,
    ):
        app.include_router(r, prefix=api_prefix)

    # Mount static frontend assets when present (Docker production build)
    static_path = Path(settings.static_dir)
    if static_path.exists() and (static_path / "index.html").exists():
        assets_dir = static_path / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "health":
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={"code": "NOT_FOUND", "message": "Not found", "details": {}},
                )
            candidate = static_path / full_path
            if candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(static_path / "index.html")

    return app


app = create_app()
