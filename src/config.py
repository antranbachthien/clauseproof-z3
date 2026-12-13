"""Configuration constants and environment loading for ClauseProof."""

from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
MODEL_NAME: str = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite")


def resolve_default_fallback_model(primary_model: str) -> str:
    """Return default paired fallback model for a given primary Gemini model."""
    normalized = (primary_model or "").strip()
    if normalized == "gemini-4-hydrogen":
        return "gemini-3.5-flash-lite"
    return "gemini-4-hydrogen"


FALLBACK_MODEL_NAME: str = os.getenv(
    "FALLBACK_MODEL_NAME", resolve_default_fallback_model(MODEL_NAME)
)
LLM_MAX_TRANSIENT_RETRIES: int = int(os.getenv("LLM_MAX_TRANSIENT_RETRIES", "3"))
LLM_RETRY_BASE_DELAY_SEC: float = float(os.getenv("LLM_RETRY_BASE_DELAY_SEC", "1.5"))

DEFAULT_CURRENCY: str = "HKD"
DEFAULT_LEASE_DURATION_MONTHS: int = 12
DEFAULT_LATE_WINDOW_DAYS: int = 30
