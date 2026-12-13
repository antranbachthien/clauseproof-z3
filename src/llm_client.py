"""Thin Google GenAI SDK wrapper with Structured Outputs and self-correction retries."""

from __future__ import annotations

import os
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import ValidationError

from src.config import GEMINI_API_KEY, MODEL_NAME
from src.schemas import TenancyContractIR


class LLMClientError(Exception):
    """Raised when Gemini configuration, API call, or schema validation fails."""


class GeminiLLMClient:
    """Wrapper around the official google-genai SDK for ClauseProof."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        temperature: float = 0.0,
        client: Any | None = None,
    ) -> None:
        resolved_model = model_name or os.getenv("MODEL_NAME") or MODEL_NAME
        self.model_name: str = resolved_model
        self.temperature: float = float(temperature)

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
            self._client = genai.Client(api_key=resolved_key)
        except Exception as exc:
            raise LLMClientError(f"Failed to initialize Gemini client: {exc}") from exc

    @staticmethod
    def _extract_usage(response: Any) -> tuple[int, int]:
        """Safely extract prompt and candidate token counts from a GenAI response."""
        meta = getattr(response, "usage_metadata", None)
        if meta is None:
            return 0, 0
        prompt_tokens = getattr(meta, "prompt_token_count", 0)
        candidate_tokens = getattr(meta, "candidates_token_count", 0)
        return int(prompt_tokens or 0), int(candidate_tokens or 0)

    def extract_structured_ir(
        self,
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 2,
    ) -> tuple[TenancyContractIR, int, int, float]:
        """Call Gemini with Structured Outputs and retry on Pydantic ValidationError."""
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
                response = self._client.models.generate_content(
                    model=self.model_name,
                    contents=current_prompt,
                    config=config,
                )
            except Exception as exc:
                total_latency_ms += (time.perf_counter() - t_start) * 1000.0
                raise LLMClientError(f"Gemini API call failed: {exc}") from exc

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
                    return (
                        validated_ir,
                        total_input_tokens,
                        total_output_tokens,
                        round(total_latency_ms, 2),
                    )
                except (ValidationError, ValueError) as exc:
                    last_error = exc

            if attempt < max_retries:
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
        try:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=user_prompt,
                config=config,
            )
        except Exception as exc:
            raise LLMClientError(f"Gemini text generation failed: {exc}") from exc

        latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        in_tok, out_tok = self._extract_usage(response)
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise LLMClientError("Gemini returned empty text response.")
        return raw_text, in_tok, out_tok, latency_ms
