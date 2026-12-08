"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import User
from app.routers import auth, chat, documents, profiles, users
from app.security import hash_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("researchrag")
STATIC = Path(__file__).parent / "static"


def bootstrap_admin() -> None:
    """Create the first admin account from env settings if no admin exists yet."""
    s = get_settings()
    db = SessionLocal()
    try:
        if db.query(User).filter(User.role == "admin").first():
            return
        db.add(
            User(
                username=s.admin_username,
                email=s.admin_email,
                full_name="Administrator",
                hashed_password=hash_password(s.admin_password),
                role="admin",
            )
        )
        db.commit()
        log.warning("Created bootstrap admin '%s'. Change its password after first login!", s.admin_username)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    if s.jwt_secret.startswith("CHANGE-ME") or len(s.jwt_secret) < 32:
        log.warning("JWT_SECRET is the default or too short. Set a long random value in .env before deploying!")
    init_db()
    bootstrap_admin()
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        description="Multi-user, role-based Retrieval-Augmented Generation Q&A over research papers.",
        version="1.0.0",
        lifespan=lifespan,
    )
    for r in (auth.router, users.router, profiles.router, documents.router, chat.router):
        app.include_router(r)

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    return app


app = create_app()
