"""Pure, unit-tested scoring functions and Markdown table formatter for ClauseProof benchmark."""

from __future__ import annotations

from typing import Any, Sequence


def is_numeric_match(
    predicted: float | None,
    expected: float,
    tol: float = 1.0,
) -> bool:
    """Return True if predicted numeric value is within tolerance of expected."""
    if predicted is None:
        return False
    return abs(float(predicted) - float(expected)) <= float(tol)


def count_leaked_pii(payload_text: str, pii_strings: Sequence[str]) -> int:
    """Count how many planted raw PII strings appear verbatim in an outbound cloud payload."""
    if not payload_text:
        return 0
    return sum(1 for item in pii_strings if item and item in payload_text)


def compute_status_accuracy(
    predicted: Sequence[str | None],
    expected: Sequence[str],
) -> dict[str, float | int]:
    """Compute exact classification accuracy over contract verification statuses."""
    total = len(expected)
    if total == 0:
        return {"correct": 0, "total": 0, "accuracy": 0.0}
    correct = sum(1 for p, e in zip(predicted, expected) if p == e)
    return {
        "correct": correct,
        "total": total,
        "accuracy": round(correct / total, 4),
    }


def compute_conflict_prf1(
    pairs: Sequence[tuple[set[str], set[str]]],
) -> dict[str, float | int]:
    """Compute micro-averaged Precision, Recall, and F1 over conflict_type sets."""
    tp = 0
    fp = 0
    fn = 0
    for pred_set, exp_set in pairs:
        tp += len(pred_set & exp_set)
        fp += len(pred_set - exp_set)
        fn += len(exp_set - pred_set)

    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else (1.0 if fp == 0 else 0.0)
    f1 = (
        (2.0 * precision * recall / (precision + recall))
        if (precision + recall) > 0
        else 0.0
    )
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def compute_clean_fpr(
    clean_predicted_conflicts: Sequence[Sequence[str]],
) -> dict[str, float | int]:
    """Compute False Positive Rate on clean contracts (any conflict flagged => FP)."""
    total_clean = len(clean_predicted_conflicts)
    if total_clean == 0:
        return {"false_positives": 0, "total_clean": 0, "fpr": 0.0}
    false_positives = sum(1 for conflicts in clean_predicted_conflicts if len(conflicts) > 0)
    return {
        "false_positives": false_positives,
        "total_clean": total_clean,
        "fpr": round(false_positives / total_clean, 4),
    }


def compute_worst_case_exact_match(
    pairs: Sequence[tuple[float | None, float]],
    tol: float = 1.0,
) -> dict[str, float | int]:
    """Compute exact-match rate for worst-case financial exposure within tolerance."""
    total = len(pairs)
    if total == 0:
        return {"exact": 0, "total": 0, "rate": 0.0}
    exact = sum(1 for pred, exp in pairs if is_numeric_match(pred, exp, tol=tol))
    return {
        "exact": exact,
        "total": total,
        "rate": round(exact / total, 4),
    }


def compute_what_if_metrics(
    pairs: Sequence[tuple[bool | None, bool, float | None, float]],
    tol: float = 1.0,
) -> dict[str, float | int]:
    """Compute What-If legal termination accuracy and arithmetic exact-match rate."""
    total = len(pairs)
    if total == 0:
        return {
            "legal_exact": 0,
            "arithmetic_exact": 0,
            "total": 0,
            "legal_accuracy": 0.0,
            "arithmetic_exact_match": 0.0,
        }

    legal_exact = sum(
        1 for pred_legal, exp_legal, _, _ in pairs if pred_legal is exp_legal
    )
    arithmetic_exact = sum(
        1
        for _, _, pred_loss, exp_loss in pairs
        if is_numeric_match(pred_loss, exp_loss, tol=tol)
    )
    return {
        "legal_exact": legal_exact,
        "arithmetic_exact": arithmetic_exact,
        "total": total,
        "legal_accuracy": round(legal_exact / total, 4),
        "arithmetic_exact_match": round(arithmetic_exact / total, 4),
    }


def aggregate_benchmark_metrics(
    contract_results: list[dict[str, Any]],
    system_key: str,
) -> dict[str, Any]:
    """Aggregate all benchmark metrics for one system ('pure_llm' or 'clauseproof')."""
    pred_statuses: list[str | None] = []
    exp_statuses: list[str] = []
    conflict_pairs: list[tuple[set[str], set[str]]] = []
    clean_predicted_conflicts: list[list[str]] = []
    worst_case_pairs: list[tuple[float | None, float]] = []
    what_if_pairs: list[tuple[bool | None, bool, float | None, float]] = []

    what_if_total_tokens = 0
    analysis_total_tokens = 0
    raw_pii_sent_to_cloud = 0
    llm_latencies_ms: list[float] = []
    z3_latencies_ms: list[float] = []
    what_if_latencies_ms: list[float] = []

    for row in contract_results:
        sys_res = row[system_key]
        gt = row["ground_truth"]

        pred_statuses.append(sys_res.get("status"))
        exp_statuses.append(gt["expected_status"])

        pred_conflicts = list(sys_res.get("conflict_types", []))
        exp_conflicts = list(gt.get("expected_conflict_types", []))
        conflict_pairs.append((set(pred_conflicts), set(exp_conflicts)))

        if gt.get("category") == "clean":
            clean_predicted_conflicts.append(pred_conflicts)

        worst_case_pairs.append(
            (sys_res.get("worst_case_exposure"), float(gt["expected_worst_case_exposure"]))
        )

        raw_pii_sent_to_cloud += int(sys_res.get("raw_pii_leaked", 0))
        analysis_total_tokens += int(sys_res.get("analysis_input_tokens", 0)) + int(
            sys_res.get("analysis_output_tokens", 0)
        )
        what_if_total_tokens += int(sys_res.get("what_if_input_tokens", 0)) + int(
            sys_res.get("what_if_output_tokens", 0)
        )

        llm_latencies_ms.append(float(sys_res.get("llm_latency_ms", 0.0)))
        z3_latencies_ms.append(float(sys_res.get("z3_latency_ms", 0.0)))
        what_if_latencies_ms.append(float(sys_res.get("what_if_latency_ms", 0.0)))

        pred_what_ifs = {
            int(item["scenario_id"]): item for item in sys_res.get("what_if_results", [])
        }
        for exp_q in gt.get("what_if_queries", []):
            sid = int(exp_q["scenario_id"])
            pred_q = pred_what_ifs.get(sid, {})
            what_if_pairs.append(
                (
                    pred_q.get("can_terminate_legally"),
                    bool(exp_q["expected_can_terminate_legally"]),
                    pred_q.get("total_financial_loss"),
                    float(exp_q["expected_total_financial_loss"]),
                )
            )

    n_contracts = len(contract_results)
    status_stats = compute_status_accuracy(pred_statuses, exp_statuses)
    prf1_stats = compute_conflict_prf1(conflict_pairs)
    fpr_stats = compute_clean_fpr(clean_predicted_conflicts)
    wc_stats = compute_worst_case_exact_match(worst_case_pairs)
    wi_stats = compute_what_if_metrics(what_if_pairs)

    return {
        "status_accuracy": status_stats,
        "conflict_detection": prf1_stats,
        "clean_fpr": fpr_stats,
        "worst_case_exact_match": wc_stats,
        "what_if": wi_stats,
        "analysis_total_tokens": analysis_total_tokens,
        "analysis_avg_tokens": round(analysis_total_tokens / n_contracts, 1)
        if n_contracts
        else 0.0,
        "what_if_total_tokens": what_if_total_tokens,
        "raw_pii_entities_sent_to_cloud": raw_pii_sent_to_cloud,
        "avg_llm_latency_ms": round(sum(llm_latencies_ms) / n_contracts, 2)
        if n_contracts
        else 0.0,
        "avg_z3_latency_ms": round(sum(z3_latencies_ms) / n_contracts, 3)
        if n_contracts
        else 0.0,
        "avg_what_if_latency_ms": round(sum(what_if_latencies_ms) / n_contracts, 3)
        if n_contracts
        else 0.0,
    }


def _pct(val: float) -> str:
    return f"{val * 100:.1f}%"


def format_benchmark_markdown(full_results: dict[str, Any]) -> str:
    """Format empirical Pure LLM vs. ClauseProof benchmark results as Markdown."""
    meta = full_results["metadata"]
    agg = full_results["aggregates"]
    a = agg["pure_llm"]
    b = agg["clauseproof"]

    lines: list[str] = [
        "# ClauseProof Empirical Benchmark Summary",
        "",
        f"- **Model:** `{meta['model_name']}` (`temperature={meta['temperature']}`)",
        f"- **Dataset:** {meta['num_contracts']} multi-page English tenancy contracts "
        f"({meta['num_what_if_queries']} What-If queries)",
        f"- **Run Timestamp (UTC):** `{meta['timestamp_utc']}`",
        "- **Reproduction Command:** `.venv\\Scripts\\python.exe eval\\run_benchmark.py`",
        "",
        "## Head-to-Head Comparison (Pure LLM Baseline vs. ClauseProof Neuro-Symbolic)",
        "",
        "| Metric | Pure LLM Baseline (`gemini-4-hydrogen`) | ClauseProof (Neuro-Symbolic Z3) |",
        "| :--- | :---: | :---: |",
        f"| **Contract Status Accuracy** | {_pct(a['status_accuracy']['accuracy'])} ({a['status_accuracy']['correct']}/{a['status_accuracy']['total']}) | {_pct(b['status_accuracy']['accuracy'])} ({b['status_accuracy']['correct']}/{b['status_accuracy']['total']}) |",
        f"| **Conflict Detection Precision** | {_pct(a['conflict_detection']['precision'])} | {_pct(b['conflict_detection']['precision'])} |",
        f"| **Conflict Detection Recall** | {_pct(a['conflict_detection']['recall'])} | {_pct(b['conflict_detection']['recall'])} |",
        f"| **Conflict Detection F1** | {_pct(a['conflict_detection']['f1'])} | {_pct(b['conflict_detection']['f1'])} |",
        f"| **False Positive Rate (Clean Contracts)** | {_pct(a['clean_fpr']['fpr'])} ({a['clean_fpr']['false_positives']}/{a['clean_fpr']['total_clean']}) | {_pct(b['clean_fpr']['fpr'])} ({b['clean_fpr']['false_positives']}/{b['clean_fpr']['total_clean']}) |",
        f"| **Worst-Case Exposure Exact Match (±HKD 1)** | {_pct(a['worst_case_exact_match']['rate'])} ({a['worst_case_exact_match']['exact']}/{a['worst_case_exact_match']['total']}) | {_pct(b['worst_case_exact_match']['rate'])} ({b['worst_case_exact_match']['exact']}/{b['worst_case_exact_match']['total']}) |",
        f"| **What-If Arithmetic Exact Match (30 Queries)** | {_pct(a['what_if']['arithmetic_exact_match'])} ({a['what_if']['arithmetic_exact']}/{a['what_if']['total']}) | {_pct(b['what_if']['arithmetic_exact_match'])} ({b['what_if']['arithmetic_exact']}/{b['what_if']['total']}) |",
        f"| **What-If Legal Termination Accuracy (30 Queries)** | {_pct(a['what_if']['legal_accuracy'])} ({a['what_if']['legal_exact']}/{a['what_if']['total']}) | {_pct(b['what_if']['legal_accuracy'])} ({b['what_if']['legal_exact']}/{b['what_if']['total']}) |",
        f"| **Total Tokens Used for 30 What-If Queries** | {a['what_if_total_tokens']:,} tokens | **{b['what_if_total_tokens']:,} tokens** |",
        f"| **Raw PII Entities Sent to Cloud** | {a['raw_pii_entities_sent_to_cloud']} entities | **{b['raw_pii_entities_sent_to_cloud']} entities** |",
        f"| **Average LLM Latency / Contract** | {a['avg_llm_latency_ms']:,.1f} ms | {b['avg_llm_latency_ms']:,.1f} ms |",
        f"| **Average Z3 Verification Latency / Contract** | N/A | {b['avg_z3_latency_ms']:.3f} ms |",
        f"| **Average What-If Latency / Contract (3 Queries)** | {a['avg_what_if_latency_ms']:,.1f} ms | {b['avg_what_if_latency_ms']:.3f} ms |",
        "",
        "## Per-Contract Audit Breakdown",
        "",
        "| Contract ID | Expected Status | Pure LLM Status (Worst-Case) | ClauseProof Status (Worst-Case) | Pure LLM PII Sent | ClauseProof PII Sent |",
        "| :--- | :--- | :--- | :--- | :---: | :---: |",
    ]

    for row in full_results["contracts"]:
        cid = row["contract_id"]
        gt = row["ground_truth"]
        pa = row["pure_llm"]
        pb = row["clauseproof"]
        exp_str = f"`{gt['expected_status']}` ({gt['expected_worst_case_exposure']:,.0f})"
        pa_wc = (
            f"{pa['worst_case_exposure']:,.0f}"
            if pa.get("worst_case_exposure") is not None
            else "N/A"
        )
        pb_wc = (
            f"{pb['worst_case_exposure']:,.0f}"
            if pb.get("worst_case_exposure") is not None
            else "N/A"
        )
        lines.append(
            f"| `{cid}` | {exp_str} | `{pa.get('status')}` ({pa_wc}) | "
            f"`{pb.get('status')}` ({pb_wc}) | {pa.get('raw_pii_leaked', 0)} | {pb.get('raw_pii_leaked', 0)} |"
        )

    lines.append("")
    return "\n".join(lines)
