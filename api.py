"""FastAPI backend wrapping the ClauseProof 4-layer neuro-symbolic verification pipeline."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Optional

import z3
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.config import (
    DEFAULT_CURRENCY,
    FALLBACK_MODEL_CHAIN,
    FALLBACK_MODEL_NAME,
    MODEL_NAME,
    PROJECT_ROOT,
    get_config_value,
    resolve_default_fallback_model,
)
from src.explainer import build_plain_summary
from src.llm_client import GeminiLLMClient, LLMClientError
from src.pdf_parser import (
    ContractParseError,
    parse_file,
    parse_pdf_bytes,
    parse_text_content,
)
from src.pii_shield import mask_text
from src.schemas import TenancyContractIR
from src.tools import (
    draft_redline_email,
    extract_contract_ir,
    run_pii_shield,
    run_z3_verification,
    simulate_what_if,
)
from src.z3_engine import _extract_base_terms

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB safety ceiling
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"
BUNDLED_SAMPLE_IR_DIR = SAMPLES_DIR / "cached_ir"

_PAGE_SPLIT_RE = re.compile(r"(?m)^\[PAGE\s+(\d+)\]\s*$")


class SampleMetadata(BaseModel):
    """Metadata describing a built-in Hong Kong tenancy demo contract."""

    id: str
    label: str
    short_title: str
    filename: str
    short_description: str
    accent_hint: str


BUILTIN_SAMPLES: list[SampleMetadata] = [
    SampleMetadata(
        id="sample_1_conflict_break_deposit",
        label="Sample 1 · Conflicting Break Clause & Deposit Trap",
        short_title="Conflicting Break Clause & Deposit Trap",
        filename="sample_1_conflict_break_deposit.pdf",
        short_description=(
            "Cross-page lock-in contradiction, 100% deposit forfeiture & HKD 54,000 exposure"
        ),
        accent_hint="CRITICAL_CONFLICT",
    ),
    SampleMetadata(
        id="sample_2_traps_renewal_latefee",
        label="Sample 2 · Hidden Auto-Renewal & Uncapped Late Fee",
        short_title="Hidden Auto-Renewal & Uncapped Late Fee",
        filename="sample_2_traps_renewal_latefee.pdf",
        short_description=(
            "Silent 12% rent escalation trap, uncapped HKD 400/day penalty & vague deduction clause"
        ),
        accent_hint="FINANCIAL_TRAP_WARNING",
    ),
    SampleMetadata(
        id="sample_3_clean_fair_contract",
        label="Sample 3 · Clean Fair Standard Lease",
        short_title="Clean Fair Standard Lease",
        filename="sample_3_clean_fair_contract.pdf",
        short_description=(
            "Consistent notice periods, refundable deposit & bounded late-fee cap (0% false positives)"
        ),
        accent_hint="VERIFIED_CLEAN",
    ),
]

_SAMPLE_LOOKUP: dict[str, SampleMetadata] = {s.id: s for s in BUILTIN_SAMPLES}
# Backwards-compatible aliases from early UI prototypes
_SAMPLE_ALIASES: dict[str, str] = {
    "sample_2_trap_renewal_latefee": "sample_2_traps_renewal_latefee",
    "sample_3_clean_fair_lease": "sample_3_clean_fair_contract",
}


class SimulateRequest(BaseModel):
    """Deterministic What-If simulation payload (0 LLM tokens)."""

    ir: TenancyContractIR
    exit_month: int = Field(default=6, ge=1, le=60)
    notice_days: int = Field(default=30, ge=0, le=365)
    late_days: int = Field(default=0, ge=0, le=180)


class PolishRedlineRequest(BaseModel):
    """Masked-only email polishing request."""

    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1, max_length=20000)
    pii_values_to_block: list[str] = Field(default_factory=list)
    primary_model: Optional[str] = None
    fallback_model: Optional[str] = None


def _resolve_runtime_models() -> tuple[str, str]:
    """Read current primary and fallback model names from env/config."""
    primary = (os.getenv("MODEL_NAME") or get_config_value("MODEL_NAME", MODEL_NAME)).strip()
    env_fallback = os.getenv("FALLBACK_MODEL_NAME")
    if env_fallback is not None and env_fallback.strip():
        fallback = env_fallback.strip()
    elif primary == MODEL_NAME:
        fallback = FALLBACK_MODEL_NAME.strip()
    else:
        fallback = resolve_default_fallback_model(primary)
    return primary, fallback


def _is_api_key_configured() -> bool:
    """Return True if a non-placeholder GEMINI_API_KEY is configured server-side."""
    key = (os.getenv("GEMINI_API_KEY") or get_config_value("GEMINI_API_KEY", "")).strip()
    return bool(key) and key != "your_api_key_here"


def _sanitize_error(message: str, secrets_to_scrub: list[str | None] | None = None) -> str:
    """Scrub any configured or overridden API keys from error text before returning to client."""
    cleaned = str(message)
    candidates: list[str] = []
    server_key = (os.getenv("GEMINI_API_KEY") or get_config_value("GEMINI_API_KEY", "")).strip()
    if server_key and server_key != "your_api_key_here":
        candidates.append(server_key)
    if secrets_to_scrub:
        for secret in secrets_to_scrub:
            if secret and secret.strip():
                candidates.append(secret.strip())
    for secret in candidates:
        if len(secret) >= 6:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


_IR_CACHE_MAX_SIZE = 32
_IR_CACHE_TTL_SEC = 1800.0
_IR_CACHE_LOCK = threading.Lock()
# Keyed strictly by SHA-256 of masked_text + model preference (ZERO raw PII stored).
_MASKED_IR_CACHE: OrderedDict[str, tuple[float, TenancyContractIR, dict[str, Any], str]] = (
    OrderedDict()
)


def _get_cached_ir(
    cache_key: str,
) -> tuple[TenancyContractIR, dict[str, Any], str] | None:
    now = time.monotonic()
    with _IR_CACHE_LOCK:
        entry = _MASKED_IR_CACHE.get(cache_key)
        if entry is None:
            return None
        ts, ir, metrics, model_used = entry
        if (now - ts) > _IR_CACHE_TTL_SEC:
            _MASKED_IR_CACHE.pop(cache_key, None)
            return None
        _MASKED_IR_CACHE.move_to_end(cache_key)
        return ir.model_copy(deep=True), dict(metrics), model_used


def _put_cached_ir(
    cache_key: str,
    ir: TenancyContractIR,
    metrics: dict[str, Any],
    model_used: str,
) -> None:
    with _IR_CACHE_LOCK:
        _MASKED_IR_CACHE[cache_key] = (
            time.monotonic(),
            ir.model_copy(deep=True),
            dict(metrics),
            model_used,
        )
        _MASKED_IR_CACHE.move_to_end(cache_key)
        while len(_MASKED_IR_CACHE) > _IR_CACHE_MAX_SIZE:
            _MASKED_IR_CACHE.popitem(last=False)


def _load_bundled_sample_ir(
    sample_id: str,
    expected_masked_sha256: str,
) -> tuple[TenancyContractIR, dict[str, Any], str] | None:
    """Load SHA-256-verified bundled IR for built-in samples (0 Gemini API quota)."""
    snapshot_path = BUNDLED_SAMPLE_IR_DIR / f"{sample_id}.json"
    if not snapshot_path.is_file():
        return None
    try:
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if payload.get("masked_text_sha256") != expected_masked_sha256:
            return None
        ir = TenancyContractIR.model_validate(payload["ir"])
        metrics = {
            "input_tokens": int(payload.get("tokens_in", 0) or 0),
            "output_tokens": int(payload.get("tokens_out", 0) or 0),
            "latency_ms": 0.0,
        }
        model_used = str(payload.get("model_used") or MODEL_NAME).strip() or MODEL_NAME
        return ir, metrics, model_used
    except Exception:
        return None


def _build_llm_client(
    api_key: str | None = None,
    model_name: str | None = None,
    fallback_model_name: str | None = None,
) -> GeminiLLMClient:
    """Instantiate GeminiLLMClient (isolated helper to simplify testing and overrides)."""
    clean_key = api_key.strip() if api_key and api_key.strip() else None
    clean_model = model_name.strip() if model_name and model_name.strip() else None
    clean_fallback = (
        fallback_model_name.strip()
        if fallback_model_name and fallback_model_name.strip()
        else None
    )
    return GeminiLLMClient(
        api_key=clean_key,
        model_name=clean_model,
        fallback_model_name=clean_fallback,
        extra_fallback_models=FALLBACK_MODEL_CHAIN,
    )


_ORIGINAL_BUILD_LLM_CLIENT = _build_llm_client


def _split_marked_pages(
    marked_text: str, fallback_pages: list[tuple[int, str]]
) -> list[dict[str, Any]]:
    """Split [PAGE N]-delimited text back into aligned page dicts."""
    matches = list(_PAGE_SPLIT_RE.finditer(marked_text))
    if not matches:
        return [
            {"page_number": page_num, "text": page_text.strip()}
            for page_num, page_text in fallback_pages
        ]

    pages: list[dict[str, Any]] = []
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(marked_text)
        body = marked_text[start:end].strip()
        pages.append({"page_number": page_num, "text": body})
    return pages


def _split_email_subject_body(raw_email: str) -> dict[str, str]:
    """Split deterministic or polished negotiation email into subject and body fields."""
    lines = raw_email.strip().splitlines()
    if lines and lines[0].lower().startswith("subject:"):
        subject = lines[0].split(":", 1)[1].strip()
        body = "\n".join(lines[1:]).lstrip("\n")
        return {"subject": subject, "body": body}
    return {"subject": "Proposed Clarifications to Tenancy Agreement", "body": raw_email.strip()}


def _build_smt_audit_log(
    ir: TenancyContractIR,
    report: Any,
    z3_version: str,
) -> str:
    """Build a truthful, structured SMT audit trace from real Z3 verification outputs."""
    lease_duration, monthly_rent, deposit_months, currency = _extract_base_terms(ir)
    deposit_total = round(monthly_rent * deposit_months, 2)
    worst_exposure = max((t.calculated_loss for t in report.worst_case_traps), default=0.0)

    lines: list[str] = [
        f"[INIT]  Z3 {z3_version} Solver (unsat_core=True) + Z3 Optimize",
        (
            f"[LOAD]  TenancyContractIR(title={ir.contract_title!r}, "
            f"duration={lease_duration}m, rent={currency} {monthly_rent:,.2f}, "
            f"deposit={currency} {deposit_total:,.2f})"
        ),
        (
            f"[RULES] terms={len(ir.terms)} | exit_rules={len(ir.exit_rules)} | "
            f"renewal_rules={len(ir.renewal_rules)} | late_payment_rules={len(ir.late_payment_rules)} | "
            f"ambiguous={len(ir.unverified_ambiguous_clauses)}"
        ),
    ]

    if report.status == "INCOMPLETE_TEMPLATE":
        indicators = list(report.template_indicators or ir.template_indicators)
        ind_str = ", ".join(indicators) if indicators else "blank core fields"
        lines.append(
            f"[TMPL]  Unfilled template detected ({ind_str}) -> conflict alarms suppressed until core terms are completed"
        )
    elif report.conflicts:
        for conflict in report.conflicts:
            core = ", ".join(conflict.unsat_core_labels)
            lines.append(
                f"[UNSAT] {conflict.conflict_id} ({conflict.conflict_type}) | core=[{core}]"
            )
            lines.append(f"        proof: {conflict.z3_formal_proof}")
        if getattr(report, "minimal_unsat_core_labels", None):
            lines.append(
                f"[CORE]  Minimal UNSAT Core (core.minimize=True): "
                f"[{', '.join(report.minimal_unsat_core_labels)}]"
            )
    else:
        lines.append("[SAT]   All 5 formal conflict assertion classes checked -> 0 UNSAT contradictions")

    if report.worst_case_traps:
        for trap in report.worst_case_traps:
            lines.append(
                f"[OPT]   {trap.trap_id} ({trap.title}) -> {trap.currency} {trap.calculated_loss:,.2f}"
            )
            lines.append(f"        formula: {trap.explanation_formula}")
    else:
        lines.append("[OPT]   Z3 Optimize worst-case financial trap synthesis -> 0 traps")

    if report.ambiguous_clauses:
        for idx, amb in enumerate(report.ambiguous_clauses, start=1):
            lines.append(
                f"[SCAN]  AMB-{idx:02d} {amb.clause_id} (Page {amb.page_number}): \"{amb.quote}\""
            )

    lines.append(
        f"[DONE]  status={report.status} | conflicts={len(report.conflicts)} | "
        f"traps={len(report.worst_case_traps)} | ambiguous={len(report.ambiguous_clauses)} | "
        f"worst_case={currency} {worst_exposure:,.2f} | solve_ms={report.z3_solve_time_ms:.2f}"
    )
    return "\n".join(lines)


def _compute_what_if_bundle(
    ir: TenancyContractIR,
    exit_month: int,
    notice_days: int,
    late_days: int,
) -> dict[str, Any]:
    """Run deterministic Z3 What-If scenario + 12-month simulation curve (0 LLM tokens)."""
    t_start = time.perf_counter()
    scenario = simulate_what_if(
        ir=ir,
        exit_month=exit_month,
        notice_days=notice_days,
        late_days=late_days,
    )

    curve: list[dict[str, Any]] = []
    for month in range(1, 13):
        month_res = simulate_what_if(
            ir=ir,
            exit_month=month,
            notice_days=notice_days,
            late_days=late_days,
        )
        curve.append(
            {
                "month": month,
                "month_label": f"M{month}",
                "total_financial_loss": month_res.total_financial_loss,
                "net_deposit_refund": month_res.net_deposit_refund,
                "early_exit_penalty": month_res.early_exit_penalty,
                "forfeited_deposit": month_res.forfeited_deposit,
                "late_fee": month_res.late_fee,
                "can_terminate_legally": month_res.can_terminate_legally,
                "has_conflicting_rules": month_res.has_conflicting_rules,
            }
        )

    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 3)
    return {
        "scenario": scenario.model_dump(),
        "curve": curve,
        "z3_solve_ms": elapsed_ms,
        "llm_tokens_used": 0,
    }


app = FastAPI(
    title="ClauseProof API",
    description="Neuro-Symbolic Residential Tenancy Contract Verifier (PII Shield + Gemini + Z3)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:7860",
        "http://127.0.0.1:7860",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def get_health() -> dict[str, Any]:
    """Return backend health, real Z3 solver version, configured models, and key status boolean."""
    primary_model, fallback_model = _resolve_runtime_models()
    return {
        "status": "ok",
        "z3_version": z3.get_version_string(),
        "primary_model": primary_model,
        "fallback_model": fallback_model,
        "api_key_configured": _is_api_key_configured(),
    }


@app.get("/api/samples")
def list_samples() -> dict[str, Any]:
    """List the 3 built-in Hong Kong tenancy samples from data/samples/."""
    available = [
        sample.model_dump()
        for sample in BUILTIN_SAMPLES
        if (SAMPLES_DIR / sample.filename).exists()
    ]
    return {"samples": available}


@app.post("/api/verify")
async def verify_contract_endpoint(
    sample_id: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    api_key_override: Optional[str] = Form(default=None),
    primary_model: Optional[str] = Form(default=None),
    fallback_model: Optional[str] = Form(default=None),
    bypass_cache: bool = Form(default=False),
    x_gemini_api_key: Optional[str] = Header(default=None, alias="X-Gemini-Api-Key"),
) -> dict[str, Any]:
    """Execute the full 4-layer ClauseProof pipeline on a built-in sample or uploaded .pdf/.txt."""
    if not sample_id and file is None:
        raise HTTPException(
            status_code=400,
            detail="Please provide either a 'sample_id' or an uploaded '.pdf'/'.txt' contract file.",
        )

    effective_key = (api_key_override or x_gemini_api_key or "").strip() or None
    resolved_sample_id: Optional[str] = None
    filename: str
    contract_title_hint: str

    try:
        if file is not None:
            filename = Path(file.filename or "uploaded_contract.txt").name
            suffix = Path(filename).suffix.lower()
            if suffix not in {".pdf", ".txt"}:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Unsupported file type '{suffix or 'unknown'}'. "
                        "Only .pdf and .txt tenancy contracts are supported."
                    ),
                )
            raw_bytes = await file.read()
            if not raw_bytes:
                raise HTTPException(status_code=400, detail="The uploaded contract file is empty.")
            if len(raw_bytes) > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=400,
                    detail="File exceeds the 10 MB size limit.",
                )
            if suffix == ".pdf":
                pages = await run_in_threadpool(parse_pdf_bytes, raw_bytes)
            else:
                try:
                    raw_text = raw_bytes.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Unable to decode text file as UTF-8: {exc}",
                    ) from exc
                pages = await run_in_threadpool(parse_text_content, raw_text)
            contract_title_hint = Path(filename).stem.replace("_", " ").strip() or "Uploaded Tenancy Agreement"
        else:
            canonical_id = _SAMPLE_ALIASES.get(sample_id or "", sample_id or "")
            sample_meta = _SAMPLE_LOOKUP.get(canonical_id)
            if sample_meta is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown sample_id '{sample_id}'. Call GET /api/samples for valid IDs.",
                )
            sample_path = SAMPLES_DIR / sample_meta.filename
            if not sample_path.exists():
                raise HTTPException(
                    status_code=404,
                    detail=f"Sample file not found on disk: {sample_meta.filename}",
                )
            resolved_sample_id = sample_meta.id
            filename = sample_meta.filename
            contract_title_hint = sample_meta.short_title
            pages = await run_in_threadpool(parse_file, sample_path)
    except HTTPException:
        raise
    except ContractParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Layer 1: Local PII Shield (deterministic, strictly on-device / local server before LLM)
    pii_result = await run_in_threadpool(run_pii_shield, pages)
    masked_pages = _split_marked_pages(pii_result.masked_text, pages)
    original_pages = _split_marked_pages(pii_result.original_text, pages)

    # Layer 2: Gemini Structured Formalizer (masked_text ONLY) + Bundled Sample IR / Session Cache
    cache_eligible = (
        (not bypass_cache)
        and (effective_key is None)
        and (_build_llm_client is _ORIGINAL_BUILD_LLM_CLIENT)
    )
    masked_digest = hashlib.sha256(pii_result.masked_text.encode("utf-8")).hexdigest()
    cache_key = f"{masked_digest}|{(primary_model or '').strip()}" if cache_eligible else ""
    ir_source = "live_gemini"

    try:
        bundled = (
            _load_bundled_sample_ir(resolved_sample_id, masked_digest)
            if (cache_eligible and resolved_sample_id is not None)
            else None
        )
        if bundled is not None:
            ir, llm_metrics, model_used = bundled
            ir_source = "bundled_sample_ir"
        else:
            cached = _get_cached_ir(cache_key) if cache_eligible else None
            if cached is not None:
                ir, llm_metrics, model_used = cached
                llm_metrics["latency_ms"] = 0.0
                ir_source = "memory_cache"
            else:
                llm_client = _build_llm_client(
                    api_key=effective_key,
                    model_name=primary_model,
                    fallback_model_name=fallback_model,
                )
                ir, llm_metrics = await run_in_threadpool(
                    extract_contract_ir, pii_result=pii_result, llm_client=llm_client
                )
                model_used = getattr(llm_client, "last_used_model", None) or getattr(
                    llm_client, "model_name", MODEL_NAME
                )
                ir_source = "live_gemini"
                if cache_eligible:
                    _put_cached_ir(cache_key, ir, llm_metrics, model_used)

        if not ir.contract_title.strip():
            ir = ir.model_copy(update={"contract_title": contract_title_hint})
    except LLMClientError as exc:
        safe_msg = _sanitize_error(str(exc), [effective_key])
        upper_msg = safe_msg.upper()
        if "API_KEY" in upper_msg or "UNAUTHENTICATED" in upper_msg:
            status_code = 401
        elif any(k in upper_msg for k in ("503", "504", "429", "UNAVAILABLE", "DEADLINE")):
            status_code = 503
        else:
            status_code = 502
        raise HTTPException(status_code=status_code, detail=safe_msg) from exc
    except Exception as exc:
        safe_msg = _sanitize_error(f"Formalization failed: {exc}", [effective_key])
        raise HTTPException(status_code=500, detail=safe_msg) from exc

    # Layer 3: Deterministic Z3 SMT Verification & Worst-Case Trap Synthesis
    report = await run_in_threadpool(run_z3_verification, ir=ir, llm_metrics=llm_metrics)
    summary = build_plain_summary(ir=ir, report=report)
    z3_version = z3.get_version_string()
    _, _, _, currency = _extract_base_terms(ir)
    worst_case_exposure = round(
        max((t.calculated_loss for t in report.worst_case_traps), default=0.0),
        2,
    )
    smt_audit_log = _build_smt_audit_log(ir=ir, report=report, z3_version=z3_version)

    # Layer 3C: Initial deterministic What-If scenario (Month 6, 30d notice, 0d late) + 12-month curve
    what_if_initial = await run_in_threadpool(
        _compute_what_if_bundle,
        ir=ir,
        exit_month=6,
        notice_days=30,
        late_days=0,
    )

    # Layer 4: Deterministic masked redline email (0 extra LLM tokens)
    raw_email = await run_in_threadpool(
        draft_redline_email,
        ir=ir,
        report=report,
        pii_result=pii_result,
        llm_client=None,
        rehydrate=False,
    )
    redline_draft = _split_email_subject_body(raw_email)

    return {
        "document": {
            "filename": filename,
            "sample_id": resolved_sample_id,
            "masked_text": pii_result.masked_text,
            "original_text": pii_result.original_text,
            "masked_pages": masked_pages,
            "original_pages": original_pages,
            "pii_map": [entity.model_dump() for entity in pii_result.entities_masked],
            "pii_summary": dict(pii_result.entity_counts),
        },
        "ir": ir.model_dump(),
        "verification": {
            "status": report.status,
            "summary": summary,
            "conflicts": [c.model_dump() for c in report.conflicts],
            "worst_case_traps": [t.model_dump() for t in report.worst_case_traps],
            "ambiguous_clauses": [a.model_dump() for a in report.ambiguous_clauses],
            "minimal_unsat_core_labels": list(report.minimal_unsat_core_labels),
            "template_indicators": list(report.template_indicators or ir.template_indicators),
            "worst_case_exposure": worst_case_exposure,
            "currency": currency or DEFAULT_CURRENCY,
            "z3_solve_time_ms": report.z3_solve_time_ms,
            "smt_audit_log": smt_audit_log,
        },
        "what_if_initial": what_if_initial,
        "redline_draft": redline_draft,
        "telemetry": {
            "model_used": model_used,
            "ir_source": ir_source,
            "llm_latency_ms": float(llm_metrics.get("latency_ms", 0.0) or 0.0),
            "z3_solve_ms": report.z3_solve_time_ms,
            "tokens_in": int(llm_metrics.get("input_tokens", 0) or 0),
            "tokens_out": int(llm_metrics.get("output_tokens", 0) or 0),
            "pii_masked_count": len(pii_result.entities_masked),
            "z3_version": z3_version,
        },
    }


@app.post("/api/simulate")
def simulate_endpoint(payload: SimulateRequest) -> dict[str, Any]:
    """Run deterministic Z3 What-If simulation + 12-month impact curve (0 LLM tokens)."""
    return _compute_what_if_bundle(
        ir=payload.ir,
        exit_month=payload.exit_month,
        notice_days=payload.notice_days,
        late_days=payload.late_days,
    )


@app.post("/api/redline/polish")
def polish_redline_endpoint(
    payload: PolishRedlineRequest,
    x_gemini_api_key: Optional[str] = Header(default=None, alias="X-Gemini-Api-Key"),
) -> dict[str, Any]:
    """Optional masked-only Gemini polishing endpoint; rejects any payload containing raw PII."""
    combined = f"Subject: {payload.subject.strip()}\n\n{payload.body.strip()}"
    combined_lower = combined.lower()

    # Security Gate 1: Reject if any known local original PII value appears in the draft
    for raw_val in payload.pii_values_to_block:
        candidate = (raw_val or "").strip()
        if len(candidate) >= 3 and candidate.lower() in combined_lower:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Zero-PII protection blocked this request: raw personal information was "
                    "detected in the email draft. Switch off 'Rehydrate Real PII Locally' "
                    "before cloud polishing."
                ),
            )

    # Security Gate 2: Run Layer 1 PII detector to ensure no unmasked PII slips through
    pii_scan = mask_text(combined, page_number=1)
    if pii_scan.entities_masked:
        found_types = sorted({e.entity_type for e in pii_scan.entities_masked})
        raise HTTPException(
            status_code=400,
            detail=(
                f"Zero-PII protection blocked this request: detected unmasked PII categories "
                f"({', '.join(found_types)}). Only masked drafts may be sent to Gemini."
            ),
        )

    effective_key = (x_gemini_api_key or "").strip() or None
    system_prompt = (
        "You are a polite tenant contract assistant. Polish the provided MASKED negotiation "
        "email so it is concise, constructive, and professional. Keep EVERY clause citation, "
        "page number, monetary figure, and masked placeholder (such as [PERSON_1], [ADDRESS_1]) "
        "strictly intact. Start the first line with 'Subject: '."
    )
    user_prompt = (
        "Polish this masked negotiation email while preserving all placeholders, citations, "
        f"and numbers verbatim:\n\n{combined}"
    )

    try:
        llm_client = _build_llm_client(
            api_key=effective_key,
            model_name=payload.primary_model,
            fallback_model_name=payload.fallback_model,
        )
        polished_raw, in_tok, out_tok, latency_ms = llm_client.generate_text(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        model_used = getattr(llm_client, "last_used_model", None) or getattr(
            llm_client, "model_name", MODEL_NAME
        )
    except LLMClientError as exc:
        safe_msg = _sanitize_error(str(exc), [effective_key])
        raise HTTPException(status_code=502, detail=safe_msg) from exc

    split = _split_email_subject_body(polished_raw)
    return {
        "subject": split["subject"] or payload.subject.strip(),
        "body": split["body"] or payload.body.strip(),
        "model_used": model_used,
        "tokens_in": in_tok,
        "tokens_out": out_tok,
        "latency_ms": latency_ms,
    }


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str) -> FileResponse:
    """Serve built Vite SPA assets from frontend/dist when present; 404 on unknown /api routes."""
    normalized = full_path.lstrip("/")
    if normalized == "api" or normalized.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")

    if not FRONTEND_DIST_DIR.exists():
        raise HTTPException(
            status_code=404,
            detail="Frontend production build not found. Run 'npm run build' in frontend/.",
        )

    dist_root = FRONTEND_DIST_DIR.resolve()
    if normalized:
        candidate = (dist_root / normalized).resolve()
        if candidate.is_relative_to(dist_root) and candidate.is_file():
            return FileResponse(candidate)

    index_file = dist_root / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="frontend/dist/index.html not found.")
    return FileResponse(index_file)
