import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, dashboard, operations, resources, v2
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, apply_sqlite_v2_migrations, engine
from app.security.middleware import RateLimitMiddleware, SecurityHeadersMiddleware
from app.services.seed_service import seed_festival

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("festrescue")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    apply_sqlite_v2_migrations()
    db = SessionLocal()
    try:
        seed_festival(db, reset=False, generate_initial_schedule=True, generate_ai=False)
        logger.info("FestRescue AI database ready and seeded.")
    except Exception as exc:
        logger.error("Startup seed error: %s", exc)
    finally:
        db.close()
    yield


app = FastAPI(
    title="FestRescue AI API",
    description="AI-powered college festival planning, OR-Tools CP-SAT scheduling, and crisis recovery platform.",
    version="1.0.0",
    lifespan=lifespan,
)

# Security & Rate Limiting Middleware
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=settings.rate_limit_per_minute)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.exception_handler(Exception)
async def safe_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please retry or contact an administrator."},
    )


@app.get("/api/health", tags=["Health"])
@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.environment,
        "ai_configured": settings.ai_configured,
    }


app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(resources.router)
app.include_router(operations.router)
app.include_router(v2.router)

