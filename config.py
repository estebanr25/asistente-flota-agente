"""
Configuration loaded from environment variables via python-dotenv.

In development: copy .env.example → .env and fill in values.
In production:  inject variables through the deployment platform (never commit .env).

API key note: ANTHROPIC_API_KEY is NOT read at import time so that the module
can be imported in tests without a real key.  Call require_api_key() only
immediately before making an LLM request.
"""
import os

from dotenv import load_dotenv

load_dotenv()

# --- LLM ---
ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")


def require_api_key() -> str:
    """
    Returns the Anthropic API key, failing fast with a clear message if absent.
    Call this immediately before constructing the Anthropic client —
    not at module import time — so tests can import config without a key.
    """
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY is not set.\n"
            "Add it to your .env file or export it as an environment variable.\n"
            "See .env.example for instructions."
        )
    return key


# --- Database ---
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///data/flota.db")

# --- Retrieval ---
TOP_K_BM25: int     = int(os.getenv("TOP_K_BM25",     "5"))
TOP_K_SEMANTIC: int = int(os.getenv("TOP_K_SEMANTIC",  "5"))
TOP_N_FINAL: int    = int(os.getenv("TOP_N_FINAL",     "3"))

# --- Security ---
INJECTION_DETECTION_ENABLED: bool = (
    os.getenv("INJECTION_DETECTION_ENABLED", "true").lower() == "true"
)
PII_MASKING_ENABLED: bool = (
    os.getenv("PII_MASKING_ENABLED", "true").lower() == "true"
)

# --- Agent loop guards ---
# Max tool-call iterations per turn (prevents infinite loops from misbehaving models)
MAX_TOOL_ITERATIONS: int = int(os.getenv("MAX_TOOL_ITERATIONS", "10"))
# Soft token budget per session; agent warns and stops when exceeded
SESSION_TOKEN_BUDGET: int = int(os.getenv("SESSION_TOKEN_BUDGET", "50000"))

# --- Paths ---
DOCS_DIR:  str = "data/docs"
INDEX_DIR: str = "data/index"
