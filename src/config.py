"""Configuration constants and environment loading for ClauseProof."""

from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
MODEL_NAME: str = os.getenv("MODEL_NAME", "gemini-3.5-flash-lite")

DEFAULT_CURRENCY: str = "HKD"
DEFAULT_LEASE_DURATION_MONTHS: int = 12
DEFAULT_LATE_WINDOW_DAYS: int = 30
