import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .db import Base, Document, SessionLocal, User, engine
from .rag import index, ingest
from .routers import admin, auth, chat
from .security import hash_password

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nst")


_boot_lock = threading.Lock()
_booted = False


def _bootstrap() -> None:
    """Create tables, the admin account and demo content. Idempotent, and safe if several
    processes start at once (serverless), because unique constraints make the losers roll back."""
    global _booted
    with _boot_lock:
        if _booted:
            return
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            try:
                _seed(db)
            except IntegrityError:
                db.rollback()  # another instance seeded concurrently
            index.rebuild(db)
        _booted = True
    log.info("Knowledge base: %d chunks indexed. LLM: %s / %s",
             index.size, config.LLM_PROVIDER, config.LLM_MODEL)


def _seed(db) -> None:
    if config.ADMIN_EMAIL and config.ADMIN_PASSWORD:
        admin_user = db.query(User).filter(User.email == config.ADMIN_EMAIL).first()
        if admin_user is None:
            db.add(User(email=config.ADMIN_EMAIL, first_name="Host",
                        password_hash=hash_password(config.ADMIN_PASSWORD), role="admin"))
            db.commit()
            log.info("Created admin account %s", config.ADMIN_EMAIL)
        elif admin_user.role != "admin":
            admin_user.role = "admin"
            db.commit()
    elif not db.query(User).filter(User.role == "admin").first():
        log.warning("No admin exists. Set ADMIN_EMAIL and ADMIN_PASSWORD to create one.")

    if config.SEED_DEMO and db.query(Document).count() == 0 and config.SEED_DIR.is_dir():
        for path in sorted(config.SEED_DIR.iterdir()):
            if path.suffix.lower() in {".pdf", ".txt", ".md"}:
                ingest(db, path.name, path.read_bytes())
                log.info("Seeded demo document %s", path.name)


@asynccontextmanager
async def lifespan(_: FastAPI):
    _bootstrap()
    yield


app = FastAPI(
    title="Neuron Service Tech",
    description="Document-grounded customer-support assistant",
    version="2.0.0",
    lifespan=lifespan,
)

if config.CORS_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS,
                       allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def _ensure_bootstrapped(request: Request, call_next):
    # Serverless runtimes may skip the lifespan hook; bootstrap on the first request instead.
    if not _booted:
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(_bootstrap)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok", "chunks_indexed": index.size, "llm_provider": config.LLM_PROVIDER}


# --- serve the built React app (single-image deployment) ---------------------------------
_dist = config.FRONTEND_DIST
if (_dist / "index.html").is_file():
    if (_dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        candidate = (_dist / full_path).resolve()
        if full_path and candidate.is_file() and _dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")
else:
    log.info("No frontend build at %s; serving API only.", _dist)
