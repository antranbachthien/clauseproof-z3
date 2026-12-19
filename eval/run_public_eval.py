"""Reproducible, strictly single-model evaluation runner for the 17 unedited public lease PDFs.

Key scientific controls:
- Supports `--disable-failover` to forbid fallback to any secondary Gemini model.
- Asserts programmatically that every row in an output file used the exact same model.
- Records `git_commit_sha` and `labels_file_sha256` against the untouched ground-truth file.
- Computes BOTH transparent views:
  (A) Strict Raw Label Match against untouched pre-existing ground-truth labels.
  (B) Stratified Breakdown separating Filled Public Leases vs. Unfilled Blank Templates.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.llm_client import GeminiLLMClient  # noqa: E402
from src.pdf_parser import parse_file  # noqa: E402
from src.tools import extract_contract_ir, run_pii_shield, run_z3_verification  # noqa: E402
from src.z3_engine import _extract_base_terms  # noqa: E402

DEFAULT_LABELS_PATH = PROJECT_ROOT / "eval" / "public_independent_ground_truth.json"
DEFAULT_PDF_DIR = PROJECT_ROOT / "02_KIEM_THU" / "02_17_hop_dong_cong_khai"
DEFAULT_OUT_JSON = PROJECT_ROOT / "eval" / "results" / "public_independent_eval_v2_flash_lite.json"
DEFAULT_OUT_MD = PROJECT_ROOT / "eval" / "results" / "public_independent_eval_v2_flash_lite_summary.md"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_commit_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(PROJECT_ROOT),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out
    except Exception:
        return "unknown"


def _is_filled_doc(row: dict[str, Any]) -> bool:
    """Classify a document as filled vs. unfilled strictly from its pipeline IR output."""
    ir = row.get("ir")
    if isinstance(ir, dict):
        if ir.get("is_unfilled_template") is True:
            return False
        terms = ir.get("terms") or []
        if any((t.get("monthly_rent") or 0) > 0 for t in terms):
            return True
        return not bool(ir.get("template_indicators"))
    return False


def _evaluate_one_document(
    doc: dict[str, Any],
    pdf_dir: Path,
    client: GeminiLLMClient,
    model_requested: str,
) -> dict[str, Any]:
    doc_id = doc["doc_id"]
    filename = doc["filename"]
    pdf_path = pdf_dir / filename
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Missing public PDF for {doc_id}: {pdf_path}")

    pdf_sha = _sha256_file(pdf_path)
    pages = parse_file(pdf_path)
    total_chars = sum(len(text or "") for _, text in pages)
    pii_result = run_pii_shield(pages)

    expected_status = doc["expected_status"]
    expected_has_conflict = bool(doc.get("expected_has_conflict", False))

    try:
        ir, llm_metrics = extract_contract_ir(pii_result=pii_result, llm_client=client)
        model_used = client.last_used_model
        report = run_z3_verification(ir=ir, llm_metrics=llm_metrics)
        _, _, _, currency = _extract_base_terms(ir)
        worst_exposure = round(
            max((t.calculated_loss for t in report.worst_case_traps), default=0.0),
            2,
        )
        predicted_status = report.status
        predicted_has_conflict = bool(report.conflicts)
        return {
            "doc_id": doc_id,
            "filename": filename,
            "jurisdiction": doc.get("jurisdiction", ""),
            "publisher": doc.get("publisher", ""),
            "url": doc.get("url", ""),
            "pdf_sha256": pdf_sha,
            "pages": len(pages),
            "chars": total_chars,
            "expected_status": expected_status,
            "expected_has_conflict": expected_has_conflict,
            "predicted_status": predicted_status,
            "predicted_has_conflict": predicted_has_conflict,
            "status_match": predicted_status == expected_status,
            "false_conflict": predicted_has_conflict and (not expected_has_conflict),
            "error": None,
            "model_used": model_used,
            "tokens_in": int(llm_metrics.get("input_tokens", 0) or 0),
            "tokens_out": int(llm_metrics.get("output_tokens", 0) or 0),
            "llm_latency_ms": float(llm_metrics.get("latency_ms", 0.0) or 0.0),
            "z3_solve_ms": float(report.z3_solve_time_ms),
            "currency": currency,
            "pii_masked_count": len(pii_result.entities_masked),
            "pii_entity_counts": dict(pii_result.entity_counts),
            "worst_case_exposure": worst_exposure,
            "is_unfilled_template": bool(ir.is_unfilled_template),
            "template_indicators": list(report.template_indicators or ir.template_indicators),
            "minimal_unsat_core_labels": list(report.minimal_unsat_core_labels),
            "conflicts": [c.model_dump() for c in report.conflicts],
            "traps": [t.model_dump() for t in report.worst_case_traps],
            "ambiguous_clauses": [a.model_dump() for a in report.ambiguous_clauses],
            "ir": ir.model_dump(),
        }
    except Exception as exc:
        return {
            "doc_id": doc_id,
            "filename": filename,
            "jurisdiction": doc.get("jurisdiction", ""),
            "publisher": doc.get("publisher", ""),
            "url": doc.get("url", ""),
            "pdf_sha256": pdf_sha,
            "pages": len(pages),
            "chars": total_chars,
            "expected_status": expected_status,
            "expected_has_conflict": expected_has_conflict,
            "predicted_status": "PIPELINE_ERROR",
            "predicted_has_conflict": False,
            "status_match": False,
            "false_conflict": False,
            "error": str(exc)[:500],
            "model_used": model_requested,
            "tokens_in": 0,
            "tokens_out": 0,
            "llm_latency_ms": 0.0,
            "z3_solve_ms": 0.0,
            "currency": "HKD",
            "pii_masked_count": len(pii_result.entities_masked),
            "pii_entity_counts": dict(pii_result.entity_counts),
            "worst_case_exposure": 0.0,
            "is_unfilled_template": False,
            "template_indicators": [],
            "minimal_unsat_core_labels": [],
            "conflicts": [],
            "traps": [],
            "ambiguous_clauses": [],
            "ir": None,
        }


def _compute_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    completed = sum(1 for r in rows if r["predicted_status"] != "PIPELINE_ERROR")
    pipeline_errors = total - completed
    raw_exact = sum(1 for r in rows if r["status_match"])
    false_conflicts = sum(1 for r in rows if r["false_conflict"])

    clean_rows = [r for r in rows if r["expected_status"] == "VERIFIED_CLEAN"]
    trap_rows = [r for r in rows if r["expected_status"] == "FINANCIAL_TRAP_WARNING"]
    clean_exact = sum(1 for r in clean_rows if r["predicted_status"] == "VERIFIED_CLEAN")
    trap_exact = sum(1 for r in trap_rows if r["predicted_status"] == "FINANCIAL_TRAP_WARNING")

    filled_rows = [r for r in rows if r["predicted_status"] != "PIPELINE_ERROR" and _is_filled_doc(r)]
    template_rows = [r for r in rows if r["predicted_status"] != "PIPELINE_ERROR" and not _is_filled_doc(r)]

    filled_exact = sum(1 for r in filled_rows if r["status_match"])
    filled_false_conflicts = sum(1 for r in filled_rows if r["false_conflict"])
    filled_false_traps = sum(
        1
        for r in filled_rows
        if r["expected_status"] == "VERIFIED_CLEAN" and r["predicted_status"] == "FINANCIAL_TRAP_WARNING"
    )

    tmpl_detected = sum(1 for r in template_rows if r["predicted_status"] == "INCOMPLETE_TEMPLATE")
    tmpl_false_conflicts = sum(1 for r in template_rows if r["false_conflict"])
    tmpl_trap_with_findings = sum(
        1
        for r in template_rows
        if r["expected_status"] == "FINANCIAL_TRAP_WARNING" and (r["traps"] or r["ambiguous_clauses"])
    )
    tmpl_trap_total = sum(1 for r in template_rows if r["expected_status"] == "FINANCIAL_TRAP_WARNING")

    return {
        "strict_raw_match": {
            "total_documents": total,
            "pipeline_completed": completed,
            "pipeline_errors": pipeline_errors,
            "status_exact_matches": raw_exact,
            "status_accuracy": round(raw_exact / total, 4) if total else 0.0,
            "false_conflicts_count": false_conflicts,
            "false_conflict_rate": round(false_conflicts / total, 4) if total else 0.0,
            "zero_false_conflict_count": total - false_conflicts,
            "clean_exact_matches": clean_exact,
            "clean_total": len(clean_rows),
            "trap_exact_matches": trap_exact,
            "trap_total": len(trap_rows),
        },
        "stratified_breakdown": {
            "filled_public_leases": {
                "count": len(filled_rows),
                "doc_ids": [r["doc_id"] for r in filled_rows],
                "exact_status_matches": filled_exact,
                "false_conflicts_count": filled_false_conflicts,
                "statutory_false_trap_count": filled_false_traps,
            },
            "unfilled_blank_templates": {
                "count": len(template_rows),
                "doc_ids": [r["doc_id"] for r in template_rows],
                "incomplete_template_detected": tmpl_detected,
                "false_conflicts_count": tmpl_false_conflicts,
                "pipeline_errors_count": pipeline_errors,
                "commercial_trap_docs_with_findings": tmpl_trap_with_findings,
                "commercial_trap_docs_total": tmpl_trap_total,
            },
        },
    }


def _format_markdown(payload: dict[str, Any]) -> str:
    meta = payload["metadata"]
    raw = meta["strict_raw_match"]
    strat = meta["stratified_breakdown"]
    filled = strat["filled_public_leases"]
    tmpl = strat["unfilled_blank_templates"]

    lines = [
        "# Independent Public Real-World Lease Evaluation (Phase 5C Single-Model Re-Eval)",
        "",
        f"- **Frozen Code Commit:** `{meta['git_commit_sha'][:7]}` (`{meta['git_commit_sha']}`)",
        f"- **Model Requested / Used:** `{meta['model_requested']}` (`models_used={meta['models_used']}`, `failover_disabled={meta['failover_disabled']}`)",
        f"- **Ground Truth (Untouched):** [`{meta['labels_path']}`]({meta['labels_path']}) (SHA-256: `{meta['labels_file_sha256'][:16]}...`)",
        f"- **Evaluated At (UTC):** `{meta['evaluated_at_utc']}`",
        "",
        "## View A — Strict Raw Label Match (Against Untouched `a3ac967` Labels)",
        "",
        f"- **Completed Without Pipeline Error:** `{raw['pipeline_completed']}/{raw['total_documents']}` (`{raw['pipeline_errors']}` errors)",
        f"- **Zero-False-Conflict Rate:** `{raw['zero_false_conflict_count']}/{raw['total_documents']}` (`{raw['false_conflicts_count']}` false `CRITICAL_CONFLICT` alarms)",
        f"- **Raw Exact Status Match:** `{raw['status_exact_matches']}/{raw['total_documents']}` (`{raw['status_accuracy']*100:.1f}%`)",
        f"  *(Note: The original `a3ac967` ground-truth file only had labels `VERIFIED_CLEAN` / `FINANCIAL_TRAP_WARNING` before `INCOMPLETE_TEMPLATE` existed, so every blank template now honestly classified as `INCOMPLETE_TEMPLATE` counts as a non-match under View A.)*",
        "",
        "## View B — Stratified Breakdown (Filled Leases vs. Unfilled Blank Templates)",
        "",
        "| Stratum | Count | Key Metric | Result |",
        "| :--- | :---: | :--- | :---: |",
        f"| **Filled Public Leases** (`{', '.join(filled['doc_ids']) or 'none'}`) | {filled['count']} | Exact status match / False conflicts / Statutory false traps | `{filled['exact_status_matches']}/{filled['count']}` / `{filled['false_conflicts_count']}` / `{filled['statutory_false_trap_count']}` |",
        f"| **Unfilled Blank Templates** (`{', '.join(tmpl['doc_ids']) or 'none'}`) | {tmpl['count']} | `INCOMPLETE_TEMPLATE` detected / False conflicts / Pipeline errors | `{tmpl['incomplete_template_detected']}/{tmpl['count']}` / `{tmpl['false_conflicts_count']}` / `{tmpl['pipeline_errors_count']}` |",
        f"| **Commercial Trap Templates** | {tmpl['commercial_trap_docs_total']} | Surfaced non-zero trap or ambiguous clause findings | `{tmpl['commercial_trap_docs_with_findings']}/{tmpl['commercial_trap_docs_total']}` |",
        "",
        "## Per-Document Results",
        "",
        "| ID | Document | Pages | Expected (Untouched) | Predicted | Raw Match | False Conflict | Stratum | Model & Counts |",
        "| :--- | :--- | :---: | :--- | :--- | :---: | :---: | :--- | :--- |",
    ]

    for r in payload["documents"]:
        stratum = "ERROR" if r["predicted_status"] == "PIPELINE_ERROR" else ("FILLED" if _is_filled_doc(r) else "TEMPLATE")
        counts = (
            f"{len(r['conflicts'])}C/{len(r['traps'])}T/{len(r['ambiguous_clauses'])}A"
            if r["predicted_status"] != "PIPELINE_ERROR"
            else (r["error"] or "error")[:60]
        )
        lines.append(
            f"| `{r['doc_id']}` | `{r['filename']}` ({r['jurisdiction']}) | {r['pages']} | "
            f"`{r['expected_status']}` | `{r['predicted_status']}` | "
            f"{'PASS' if r['status_match'] else 'DIFF'} | {'YES' if r['false_conflict'] else 'no'} | "
            f"{stratum} | `{r['model_used']}` · {counts} |"
        )

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run single-model 17-PDF public lease evaluation.")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="Exact Gemini model name.")
    parser.add_argument(
        "--disable-failover",
        action="store_true",
        help="Hard-disable fallback to any secondary model (strict single-model control).",
    )
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS_PATH)
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON)
    parser.add_argument("--out-md", type=Path, default=DEFAULT_OUT_MD)
    parser.add_argument("--delay", type=float, default=2.0, help="Delay between docs in seconds.")
    parser.add_argument("--max-retries", type=int, default=4, help="Transient retries on same model.")
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        default=None,
        help="Optional per-document checkpoint directory for resumable single-model runs.",
    )
    parser.add_argument("--resume", action="store_true", help="Load existing checkpoints if present.")
    args = parser.parse_args()

    gt_payload = json.loads(args.labels.read_text(encoding="utf-8"))
    labels_sha = _sha256_file(args.labels)
    commit_sha = _git_commit_sha()
    docs = gt_payload["documents"]

    client = GeminiLLMClient(
        model_name=args.model,
        disable_failover=args.disable_failover,
        max_transient_retries=args.max_retries,
        retry_base_delay_sec=2.5,
        http_timeout_ms=30000,
        temperature=0.0,
    )
    if args.disable_failover:
        assert client.model_chain == [args.model], (
            f"Failover disable invariant violated: model_chain={client.model_chain}"
        )

    ckpt_dir = args.checkpoint_dir
    if ckpt_dir is not None:
        ckpt_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"[public_eval] commit={commit_sha[:7]} model={args.model} "
        f"disable_failover={args.disable_failover} docs={len(docs)} labels_sha={labels_sha[:12]}"
    )

    rows: list[dict[str, Any]] = []
    for idx, doc in enumerate(docs, start=1):
        doc_id = doc["doc_id"]
        ckpt_file = (ckpt_dir / f"{doc_id}.json") if ckpt_dir is not None else None
        if args.resume and ckpt_file is not None and ckpt_file.is_file():
            row = json.loads(ckpt_file.read_text(encoding="utf-8"))
            if args.disable_failover and row.get("model_used") != args.model:
                raise RuntimeError(
                    f"Checkpoint {doc_id} used model {row.get('model_used')}, expected {args.model}"
                )
            rows.append(row)
            print(f"[{idx:02d}/{len(docs)}] {doc_id} (cached): {row['predicted_status']} [{row['model_used']}]")
            continue

        print(f"[{idx:02d}/{len(docs)}] {doc_id} ({doc['filename']}) ...", flush=True)
        row = _evaluate_one_document(doc, args.pdf_dir, client, args.model)
        if ckpt_file is not None:
            ckpt_file.write_text(json.dumps(row, indent=2), encoding="utf-8")
        rows.append(row)
        print(
            f"    -> pred={row['predicted_status']} exp={row['expected_status']} "
            f"match={row['status_match']} false_conf={row['false_conflict']} "
            f"model={row['model_used']} C={len(row['conflicts'])} T={len(row['traps'])} A={len(row['ambiguous_clauses'])}",
            flush=True,
        )
        if row.get("error") and args.disable_failover and "429" in row["error"].upper():
            print(f"[ABORT] Quota exhausted on {args.model} at {doc_id}; stopping cleanly without mixing models.")
            return 2
        if idx < len(docs) and args.delay > 0:
            time.sleep(args.delay)

    models_used = sorted({r["model_used"] for r in rows if r.get("model_used")})
    if args.disable_failover:
        assert len(models_used) == 1 and models_used[0] == args.model, (
            f"Single-model invariant failed: models_used={models_used}, expected={[args.model]}"
        )

    metrics = _compute_metrics(rows)
    rel_labels = str(args.labels.resolve().relative_to(PROJECT_ROOT.resolve())).replace("\\", "/")
    output_payload: dict[str, Any] = {
        "metadata": {
            "git_commit_sha": commit_sha,
            "model_requested": args.model,
            "models_used": models_used,
            "failover_disabled": bool(args.disable_failover),
            "temperature": 0.0,
            "labels_path": rel_labels,
            "labels_file_sha256": labels_sha,
            "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
            **metrics,
        },
        "documents": rows,
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(output_payload, indent=2), encoding="utf-8")
    md_text = _format_markdown(output_payload)
    args.out_md.write_text(md_text, encoding="utf-8")
    print("\n" + md_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
