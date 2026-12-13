"""Runtime configuration, read from environment variables (and an optional .env file)."""
import logging
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


def _load_dotenv() -> None:
    """Tiny .env loader so local runs need no extra dependency. Real env vars win."""
    for candidate in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


_load_dotenv()
log = logging.getLogger("nst")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


SECRET_KEY = os.getenv("SECRET_KEY") or ""
if not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(48)
    log.warning("SECRET_KEY not set: using a random key; sessions will reset on restart.")
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "168"))

_db_url = os.getenv("DATABASE_URL", "").strip()
if not _db_url:
    # Serverless hosts (Vercel) only allow writes to /tmp. Set DATABASE_URL there for real persistence.
    default_dir = "/tmp/nst" if os.getenv("VERCEL") else BASE_DIR / "data"
    data_dir = Path(os.getenv("DATA_DIR", default_dir))
    data_dir.mkdir(parents=True, exist_ok=True)
    _db_url = f"sqlite:///{(data_dir / 'nst.db').as_posix()}"
# Managed Postgres providers hand out postgres:// URLs; SQLAlchemy + psycopg 3 wants this form.
for prefix in ("postgres://", "postgresql://"):
    if _db_url.startswith(prefix):
        _db_url = "postgresql+psycopg://" + _db_url[len(prefix):]
        break
DATABASE_URL = _db_url

# --- LLM -----------------------------------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_PROVIDER = (os.getenv("LLM_PROVIDER") or ("groq" if GROQ_API_KEY else "ollama")).lower()

if LLM_PROVIDER == "groq":
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    LLM_API_KEY = GROQ_API_KEY
    LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.1-8b-instant")
elif LLM_PROVIDER == "ollama":
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    LLM_API_KEY = "ollama"
    LLM_MODEL = os.getenv("LLM_MODEL", "llama3.2")
else:  # any other OpenAI-compatible endpoint
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "120"))

# --- App ----------------------------------------------------------------------------
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SEED_DEMO = _bool("SEED_DEMO", True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))
SEED_DIR = BASE_DIR / "seed"
