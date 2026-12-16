"""Configuration constants and environment loading for ClauseProof."""

from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent


def get_config_value(key: str, default: str = "") -> str:
    """Resolve config value from environment/.env first, then Streamlit secrets, else default."""
    env_val = os.getenv(key)
    if env_val is not None and env_val.strip():
        return env_val.strip()

    try:
        import streamlit as st  # local import so non-UI modules/tests remain lightweight

        if key in st.secrets:
            secret_val = str(st.secrets.get(key, "") or "").strip()
            if secret_val:
                return secret_val
    except Exception:
        pass

    return default


LLM_PROVIDER: str = get_config_value("LLM_PROVIDER", "gemini")
GEMINI_API_KEY: str = get_config_value("GEMINI_API_KEY", "")
MODEL_NAME: str = get_config_value("MODEL_NAME", "gemini-3.5-flash-lite")


def resolve_default_fallback_model(primary_model: str) -> str:
    """Return default paired fallback model for a given primary Gemini model."""
    normalized = (primary_model or "").strip()
    if normalized == "gemini-4-hydrogen":
        return "gemini-3.5-flash-lite"
    return "gemini-4-hydrogen"


FALLBACK_MODEL_NAME: str = get_config_value(
    "FALLBACK_MODEL_NAME", resolve_default_fallback_model(MODEL_NAME)
)
FALLBACK_MODEL_CHAIN: list[str] = [
    m.strip()
    for m in get_config_value(
        "FALLBACK_MODEL_CHAIN",
        "gemini-3.1-flash-lite,gemini-3.5-flash-lite,gemini-3.8-flash,gemini-4-hydrogen",
    ).split(",")
    if m.strip()
]
LLM_MAX_TRANSIENT_RETRIES: int = int(get_config_value("LLM_MAX_TRANSIENT_RETRIES", "1"))
LLM_RETRY_BASE_DELAY_SEC: float = float(get_config_value("LLM_RETRY_BASE_DELAY_SEC", "1.0"))
LLM_HTTP_TIMEOUT_MS: int = int(get_config_value("LLM_HTTP_TIMEOUT_MS", "16000"))

DEFAULT_CURRENCY: str = "HKD"
DEFAULT_LEASE_DURATION_MONTHS: int = 12
DEFAULT_LATE_WINDOW_DAYS: int = 30
