"""Thin Google GenAI SDK wrapper with Structured Outputs and self-correction retries."""

from __future__ import annotations

import os
import random
import re
import time
from typing import Any, Callable

from google import genai
from google.genai import types
from pydantic import ValidationError

from src.config import (
    FALLBACK_MODEL_NAME,
    GEMINI_API_KEY,
    LLM_HTTP_TIMEOUT_MS,
    LLM_MAX_TRANSIENT_RETRIES,
    LLM_RETRY_BASE_DELAY_SEC,
    MODEL_NAME,
    resolve_default_fallback_model,
)
from src.schemas import TenancyContractIR


_PERMANENT_STATUS_CODES = {400, 401, 403, 404}
_TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
_PERMANENT_CODE_RE = re.compile(r"\b(?:400|401|403)\b")
_PERMANENT_KEYWORDS = (
    "INVALID_ARGUMENT",
    "API_KEY_INVALID",
    "INVALID API KEY",
    "PERMISSION_DENIED",
    "UNAUTHENTICATED",
)
_TRANSIENT_KEYWORDS = (
    "503",
    "504",
    "DEADLINE_EXCEEDED",
    "UNAVAILABLE",
    "429",
    "RESOURCE_EXHAUSTED",
    "500",
    "INTERNAL",
    "TIMEOUT",
    "TIMED OUT",
    "CONNECTION RESET",
    "TEMPORARILY UNAVAILABLE",
    "OVERLOADED",
)


def _is_timeout_error(exc: Exception) -> bool:
    """Return True for slow server/socket timeouts (e.g. 504 DEADLINE_EXCEEDED, ReadTimeout)."""
    if isinstance(exc, TimeoutError):
        return True
    if "TIMEOUT" in type(exc).__name__.upper():
        return True
    status_code = getattr(exc, "code", None)
    if status_code is None:
        status_code = getattr(exc, "status_code", None)
    if status_code == 504:
        return True
    msg_upper = str(exc).upper()
    return any(kw in msg_upper for kw in ("504", "DEADLINE_EXCEEDED", "TIMED OUT", "TIMEOUT"))


def _is_transient_error(exc: Exception) -> bool:
    """Return True only for transient API/network errors; fail fast on permanent client errors."""
    status_code = getattr(exc, "code", None)
    if status_code is None:
        status_code = getattr(exc, "status_code", None)

    if status_code in _PERMANENT_STATUS_CODES:
        return False

    msg_upper = str(exc).upper()
    if any(kw in msg_upper for kw in _PERMANENT_KEYWORDS) or _PERMANENT_CODE_RE.search(msg_upper):
        return False

    if _is_timeout_error(exc):
        return True
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    if status_code in _TRANSIENT_STATUS_CODES:
        return True
    if any(kw in msg_upper for kw in _TRANSIENT_KEYWORDS):
        return True
    return False


def _summarize_upstream_error(exc: Exception) -> str:
    """Return a clean single-line error summary without raw nested dict dumps."""
    msg = str(exc)
    upper = msg.upper()
    if "503" in upper or "UNAVAILABLE" in upper:
        return "503 UNAVAILABLE (high demand)"
    if _is_timeout_error(exc):
        return "504 DEADLINE_EXCEEDED (timeout)"
    if "429" in upper or "RESOURCE_EXHAUSTED" in upper:
        return "429 RESOURCE_EXHAUSTED (rate/quota limit)"
    if "404" in upper or "NOT_FOUND" in upper:
        return "404 NOT_FOUND"
    first_line = msg.splitlines()[0].strip() if msg else type(exc).__name__
    return first_line[:160]


class LLMClientError(Exception):
    """Raised when Gemini configuration, API call, or schema validation fails."""


class IRCompletenessError(ValueError):
    """Raised by a semantic validator when a schema-valid IR silently drops required facts."""


class GeminiLLMClient:
    """Wrapper around the official google-genai SDK for ClauseProof."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        fallback_model_name: str | None = None,
        extra_fallback_models: list[str] | None = None,
        total_deadline_sec: float | None = None,
        temperature: float = 0.0,
        max_transient_retries: int | None = None,
        retry_base_delay_sec: float | None = None,
        http_timeout_ms: int | None = None,
        disable_failover: bool = False,
        client: Any | None = None,
    ) -> None:
        resolved_model = model_name or os.getenv("MODEL_NAME") or MODEL_NAME
        self.model_name: str = resolved_model
        self.disable_failover: bool = bool(disable_failover)

        if self.disable_failover:
            self.fallback_model_name: str | None = None
            self.model_chain: list[str] = [self.model_name]
        else:
            if fallback_model_name is not None:
                raw_fallback = fallback_model_name.strip()
            elif os.getenv("FALLBACK_MODEL_NAME") is not None:
                raw_fallback = os.getenv("FALLBACK_MODEL_NAME", "").strip()
            elif self.model_name == MODEL_NAME:
                raw_fallback = FALLBACK_MODEL_NAME.strip()
            else:
                raw_fallback = resolve_default_fallback_model(self.model_name)

            self.fallback_model_name = (
                raw_fallback if (raw_fallback and raw_fallback != self.model_name) else None
            )
            self.model_chain = self._build_model_chain(
                primary=self.model_name,
                fallback=self.fallback_model_name,
                extra_fallbacks=extra_fallback_models,
            )
        self.total_deadline_sec: float = (
            42.0 if total_deadline_sec is None else max(5.0, float(total_deadline_sec))
        )
        self.last_used_model: str = self.model_name
        self.temperature: float = float(temperature)
        self.max_transient_retries: int = (
            LLM_MAX_TRANSIENT_RETRIES
            if max_transient_retries is None
            else max(0, int(max_transient_retries))
        )
        self.retry_base_delay_sec: float = (
            LLM_RETRY_BASE_DELAY_SEC
            if retry_base_delay_sec is None
            else max(0.0, float(retry_base_delay_sec))
        )
        self.http_timeout_ms: int = (
            LLM_HTTP_TIMEOUT_MS
            if http_timeout_ms is None
            else max(1000, int(http_timeout_ms))
        )

        if client is not None:
            self._client = client
            return

        resolved_key = (
            api_key if api_key is not None else (os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY)
        ).strip()
        if not resolved_key or resolved_key == "your_api_key_here":
            raise LLMClientError(
                "GEMINI_API_KEY is missing or unset. Please configure it in your .env file."
            )

        try:
            self._client = genai.Client(
                api_key=resolved_key,
                http_options=types.HttpOptions(
                    timeout=self.http_timeout_ms,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        except Exception as exc:
            raise LLMClientError(f"Failed to initialize Gemini client: {exc}") from exc

    @staticmethod
    def _build_model_chain(
        primary: str,
        fallback: str | None,
        extra_fallbacks: list[str] | None,
    ) -> list[str]:
        """Build ordered deduplicated failover chain, keeping fast flash-lite ahead of slow hydrogen."""
        chain: list[str] = [primary]
        extras = [m.strip() for m in (extra_fallbacks or []) if m and m.strip()]

        # When extra_fallbacks is provided (production path) and fallback is slow gemini-4-hydrogen,
        # prioritize healthy fast flash-lite backups ahead of hydrogen to stay well below proxy timeouts.
        if (
            extras
            and fallback == "gemini-4-hydrogen"
            and "gemini-3.1-flash-lite" in extras
        ):
            ordered_backups = extras + [fallback]
        else:
            ordered_backups = ([fallback] if fallback else []) + extras

        for candidate in ordered_backups:
            if candidate and candidate not in chain:
                chain.append(candidate)
        return chain

    @staticmethod
    def _extract_usage(response: Any) -> tuple[int, int]:
        """Safely extract prompt and candidate token counts from a GenAI response."""
        meta = getattr(response, "usage_metadata", None)
        if meta is None:
            return 0, 0
        prompt_tokens = getattr(meta, "prompt_token_count", 0)
        candidate_tokens = getattr(meta, "candidates_token_count", 0)
        return int(prompt_tokens or 0), int(candidate_tokens or 0)

    def _call_generate_content(
        self,
        model_name: str,
        contents: str,
        config: types.GenerateContentConfig,
        has_remaining_fallbacks: bool = False,
    ) -> Any:
        """Invoke generate_content with exponential backoff + jitter for transient errors."""
        # When more backup models remain in a multi-model chain, retry at most once on primary
        # and move immediately across secondary backups to minimize tail latency.
        is_primary = model_name == self.model_name
        max_retries = (
            self.max_transient_retries
            if (is_primary or not has_remaining_fallbacks)
            else 0
        )

        for attempt in range(max_retries + 1):
            try:
                return self._client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                # Avoid multiplying timeouts when backup models remain.
                if _is_timeout_error(exc) and has_remaining_fallbacks:
                    raise
                if _is_transient_error(exc) and attempt < max_retries:
                    base_delay = min(self.retry_base_delay_sec * (2**attempt), 6.0)
                    jitter = random.uniform(0.0, 0.25)
                    time.sleep(base_delay + jitter)
                    continue
                raise

    def _generate_with_fallback(
        self,
        contents: str,
        config: types.GenerateContentConfig,
        error_prefix: str,
    ) -> Any:
        """Walk model_chain on transient 503/504/429/404 errors while failing fast on 400/401/403."""
        failures: list[str] = []
        t_chain_start = time.monotonic()

        for idx, candidate in enumerate(self.model_chain):
            remaining = idx < len(self.model_chain) - 1
            if idx > 0 and (time.monotonic() - t_chain_start) >= self.total_deadline_sec:
                failures.append(f"{candidate}: skipped (deadline exceeded)")
                continue

            try:
                response = self._call_generate_content(
                    candidate,
                    contents,
                    config,
                    has_remaining_fallbacks=remaining,
                )
                self.last_used_model = candidate
                return response
            except Exception as exc:
                if not _is_transient_error(exc) and "404" not in str(exc) and "NOT_FOUND" not in str(exc).upper():
                    if idx == 0:
                        raise LLMClientError(f"{error_prefix}: {exc}") from exc
                    failures.append(f"{candidate}: {_summarize_upstream_error(exc)}")
                    raise LLMClientError(
                        f"{error_prefix} across models ({'; '.join(failures)})"
                    ) from exc

                failures.append(f"{candidate}: {_summarize_upstream_error(exc)}")
                if not remaining:
                    if len(self.model_chain) == 1:
                        raise LLMClientError(f"{error_prefix}: {exc}") from exc
                    raise LLMClientError(
                        f"{error_prefix} across {len(self.model_chain)} models "
                        f"({'; '.join(failures)}). Please click Retry in a moment."
                    ) from exc

        raise LLMClientError(
            f"{error_prefix} across models ({'; '.join(failures)})."
        )

    def extract_structured_ir(
        self,
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 2,
        semantic_validator: Callable[[TenancyContractIR], None] | None = None,
    ) -> tuple[TenancyContractIR, int, int, float]:
        """Call Gemini with Structured Outputs and retry on Pydantic or semantic validation errors.

        `semantic_validator` (optional) receives each schema-valid IR and raises
        `IRCompletenessError` when required facts (e.g. monthly rent) were silently dropped.
        """
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=TenancyContractIR,
            system_instruction=system_prompt,
            temperature=self.temperature,
        )

        total_input_tokens = 0
        total_output_tokens = 0
        total_latency_ms = 0.0
        current_prompt = user_prompt
        last_error: Exception | None = None

        for attempt in range(max_retries + 1):
            t_start = time.perf_counter()
            try:
                response = self._generate_with_fallback(
                    contents=current_prompt,
                    config=config,
                    error_prefix="Gemini API call failed",
                )
            except LLMClientError:
                total_latency_ms += (time.perf_counter() - t_start) * 1000.0
                raise

            total_latency_ms += (time.perf_counter() - t_start) * 1000.0
            in_tok, out_tok = self._extract_usage(response)
            total_input_tokens += in_tok
            total_output_tokens += out_tok

            raw_text = (getattr(response, "text", None) or "").strip()
            if not raw_text:
                last_error = ValueError("Model returned an empty response body.")
            else:
                try:
                    validated_ir = TenancyContractIR.model_validate_json(raw_text)
                    if semantic_validator is not None:
                        semantic_validator(validated_ir)
                    return (
                        validated_ir,
                        total_input_tokens,
                        total_output_tokens,
                        round(total_latency_ms, 2),
                    )
                except (ValidationError, ValueError) as exc:
                    last_error = exc

            if attempt < max_retries:
                if isinstance(last_error, IRCompletenessError):
                    current_prompt = (
                        f"{user_prompt}\n\n"
                        f"--- VALIDATION ERROR ON PREVIOUS ATTEMPT ({attempt + 1}) ---\n"
                        f"Your previous JSON was schema-valid but INCOMPLETE:\n"
                        f"{last_error}\n\n"
                        f"Previous incomplete output:\n{raw_text}\n\n"
                        f"Re-extract the FULL TenancyContractIR. Copy every stated figure verbatim "
                        f"from the contract text: `monthly_rent`, `currency`, `security_deposit_months` "
                        f"and/or `security_deposit_amount`, `lease_duration_months`, and every penalty "
                        f"(`penalty_in_rent_months`) and forfeiture ratio (`forfeit_deposit_ratio`). "
                        f"Never output 0 or null for a figure that is explicitly written in the text. "
                        f"Return valid JSON only."
                    )
                else:
                    current_prompt = (
                        f"{user_prompt}\n\n"
                        f"--- VALIDATION ERROR ON PREVIOUS ATTEMPT ({attempt + 1}) ---\n"
                        f"Your previous JSON output failed Pydantic validation:\n"
                        f"{last_error}\n\n"
                        f"Previous invalid output:\n{raw_text or '<empty>'}\n\n"
                        f"Fix ONLY the JSON structure/types to satisfy TenancyContractIR strictly. "
                        f"Return valid JSON only."
                    )

        raise LLMClientError(
            f"Failed to produce valid TenancyContractIR after {max_retries + 1} attempts: {last_error}"
        )

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
    ) -> tuple[str, int, int, float]:
        """Generate plain text (used optionally for drafting polite negotiation emails)."""
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.temperature if temperature is None else float(temperature),
        )

        t_start = time.perf_counter()
        response = self._generate_with_fallback(
            contents=user_prompt,
            config=config,
            error_prefix="Gemini text generation failed",
        )

        latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        in_tok, out_tok = self._extract_usage(response)
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise LLMClientError("Gemini returned empty text response.")
        return raw_text, in_tok, out_tok, latency_ms
