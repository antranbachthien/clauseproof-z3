"""Layer 3: Deterministic Z3 SMT compiler for conflict detection, trap synthesis, and What-If simulation."""

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import z3

from src.config import (
    DEFAULT_CURRENCY,
    DEFAULT_LATE_WINDOW_DAYS,
    DEFAULT_LEASE_DURATION_MONTHS,
)
from src.schemas import (
    ClauseRef,
    ConflictFinding,
    ExitRuleClause,
    LatePaymentClause,
    TenancyContractIR,
    TrapFinding,
    VerificationReport,
    WhatIfResult,
)


def z3_real_to_float(val: object) -> float:
    """Safely convert a Z3 numeric/RatNumRef/IntNumRef/AlgebraicNumRef value to Python float."""
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, z3.IntNumRef):
        return float(val.as_long())
    if hasattr(val, "numerator_as_long") and hasattr(val, "denominator_as_long"):
        denom = val.denominator_as_long()
        return float(val.numerator_as_long()) / float(denom if denom != 0 else 1)
    if isinstance(val, z3.AlgebraicNumRef):
        approx = val.approx(10)
        return z3_real_to_float(approx)
    return float(str(val).rstrip("?"))


def _to_real(val: float | int) -> z3.RatNumRef:
    """Convert Python int/float cleanly to a Z3 RealVal without binary float artifacts."""
    if isinstance(val, int):
        return z3.RealVal(val)
    return z3.RealVal(f"{float(val):.10f}")


def _extract_base_terms(ir: TenancyContractIR) -> Tuple[int, float, float, str]:
    """Extract lease duration, monthly rent, deposit months, and currency with safe fallbacks."""
    lease_duration: Optional[int] = None
    monthly_rent: Optional[float] = None
    deposit_months: Optional[float] = None
    deposit_amount: Optional[float] = None
    currency: Optional[str] = None

    # Prefer the first POSITIVE value: the LLM may split terms across several entries and
    # emit 0 placeholders on some, which must not shadow the real figure on a later entry.
    for term in ir.terms:
        if lease_duration is None and term.lease_duration_months is not None and term.lease_duration_months > 0:
            lease_duration = term.lease_duration_months
        if monthly_rent is None and term.monthly_rent is not None and term.monthly_rent > 0:
            monthly_rent = term.monthly_rent
        if deposit_months is None and term.security_deposit_months is not None and term.security_deposit_months > 0:
            deposit_months = term.security_deposit_months
        if deposit_amount is None and term.security_deposit_amount is not None and term.security_deposit_amount > 0:
            deposit_amount = term.security_deposit_amount
        if currency is None and term.currency:
            currency = term.currency

    # Derive deposit months from an absolute deposit amount when only the amount is stated.
    if deposit_months is None and deposit_amount is not None and monthly_rent:
        deposit_months = deposit_amount / monthly_rent

    return (
        lease_duration if lease_duration is not None and lease_duration > 0 else DEFAULT_LEASE_DURATION_MONTHS,
        float(monthly_rent) if monthly_rent is not None and monthly_rent >= 0 else 0.0,
        float(deposit_months) if deposit_months is not None and deposit_months >= 0 else 0.0,
        currency or DEFAULT_CURRENCY,
    )


def _rule_month_window(rule: ExitRuleClause, lease_duration: int) -> Tuple[int, int]:
    """Return half-open active month interval [start, end) for an ExitRuleClause."""
    start = rule.applies_from_month if rule.applies_from_month is not None else 1
    if rule.applies_before_month is not None:
        end = rule.applies_before_month
    elif rule.rule_type == "break_clause":
        end = lease_duration + 1
    else:
        end = max(2, lease_duration)
    return start, end


def _financial_month_window(rule: ExitRuleClause, lease_duration: int) -> Tuple[int, int]:
    """Return half-open interval [start, end) where early-exit financial penalties/forfeitures apply."""
    start = rule.applies_from_month if rule.applies_from_month is not None else 1
    if rule.applies_before_month is not None:
        end = rule.applies_before_month
    else:
        end = max(2, lease_duration)
    return start, end


def _daily_late_rate(rule: LatePaymentClause, monthly_rent: float) -> Optional[float]:
    """Compute daily late fee amount from fixed daily amount or daily percentage of rent."""
    if rule.daily_late_fee_amount is not None:
        return float(rule.daily_late_fee_amount)
    if rule.daily_late_fee_percent is not None and monthly_rent > 0:
        return float(monthly_rent) * float(rule.daily_late_fee_percent) / 100.0
    return None


def _dedup_clauses(clauses: List[ClauseRef]) -> List[ClauseRef]:
    """Deduplicate ClauseRef objects while preserving order."""
    seen: set[Tuple[str, int, str]] = set()
    unique: List[ClauseRef] = []
    for ref in clauses:
        key = (ref.clause_id, ref.page_number, ref.quote)
        if key not in seen:
            seen.add(key)
            unique.append(ref)
    return unique


def _max_z3_expr(exprs: List[z3.ArithRef], default: z3.ArithRef) -> z3.ArithRef:
    """Fold a list of Z3 arithmetic expressions into their symbolic maximum."""
    if not exprs:
        return default
    acc = exprs[0]
    for item in exprs[1:]:
        acc = z3.If(item > acc, item, acc)
    return acc


def detect_conflicts(ir: TenancyContractIR) -> List[ConflictFinding]:
    """Mode A: Detect all 5 formal UNSAT conflict classes using isolated Z3 Solvers."""
    lease_duration, monthly_rent, _, currency = _extract_base_terms(ir)
    findings: List[ConflictFinding] = []
    counter = 0

    def next_id() -> str:
        nonlocal counter
        counter += 1
        return f"CONF-{counter:02d}"

    # 1. LOCK_IN_VS_BREAK_CLAUSE
    break_candidates = [r for r in ir.exit_rules if r.allow_termination is True]
    lock_candidates = [r for r in ir.exit_rules if r.allow_termination is False]
    for b_idx, brk in enumerate(break_candidates):
        b_start, b_end = _rule_month_window(brk, lease_duration)
        for l_idx, lck in enumerate(lock_candidates):
            l_start, l_end = _rule_month_window(lck, lease_duration)
            overlap_start = max(b_start, l_start)
            overlap_end = min(b_end, l_end)
            if overlap_start >= overlap_end:
                continue

            witness_m = overlap_start
            s = z3.Solver()
            s.set(unsat_core=True)
            exit_month = z3.Int("exit_month")
            can_terminate = z3.Bool("can_terminate")
            s.add(exit_month == witness_m)

            lbl_brk = f"{brk.ref.clause_id} [break_{b_idx}]"
            lbl_lck = f"{lck.ref.clause_id} [lock_in_{l_idx}]"
            c_brk = z3.Implies(
                z3.And(exit_month >= b_start, exit_month < b_end),
                can_terminate == True,  # noqa: E712
            )
            c_lck = z3.Implies(
                z3.And(exit_month >= l_start, exit_month < l_end),
                can_terminate == False,  # noqa: E712
            )
            s.assert_and_track(c_brk, lbl_brk)
            s.assert_and_track(c_lck, lbl_lck)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="LOCK_IN_VS_BREAK_CLAUSE",
                        severity="CRITICAL",
                        witness_scenario=f"Attempting early exit at Month {witness_m}",
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([brk.ref, lck.ref]),
                        z3_formal_proof=(
                            f"witness(exit_month == {witness_m}): "
                            f"Implies({b_start} <= exit_month < {b_end}, can_terminate == True) "
                            f"AND Implies({l_start} <= exit_month < {l_end}, can_terminate == False) -> UNSAT"
                        ),
                    )
                )

    # 2. DEPOSIT_REFUND_VS_FORFEITURE
    refund_rules = [r for r in ir.exit_rules if r.deposit_refundable_if_conditions_met is True]
    forfeit_rules = [
        r
        for r in ir.exit_rules
        if r.forfeit_deposit_ratio is not None and r.forfeit_deposit_ratio > 0
    ]
    for r_idx, ref_rule in enumerate(refund_rules):
        r_start, r_end = _rule_month_window(ref_rule, lease_duration)
        for f_idx, for_rule in enumerate(forfeit_rules):
            f_start, f_end = _rule_month_window(for_rule, lease_duration)
            overlap_start = max(r_start, f_start)
            overlap_end = min(r_end, f_end)
            if overlap_start >= overlap_end:
                continue

            witness_m = overlap_start
            forfeit_ratio = min(1.0, max(0.0, float(for_rule.forfeit_deposit_ratio or 0.0)))
            expected_after_forfeit = 1.0 - forfeit_ratio

            s = z3.Solver()
            s.set(unsat_core=True)
            exit_month = z3.Int("exit_month")
            refund_ratio = z3.Real("refund_ratio")
            s.add(exit_month == witness_m)
            s.add(refund_ratio >= _to_real(0.0), refund_ratio <= _to_real(1.0))

            lbl_ref = f"{ref_rule.ref.clause_id} [refund_{r_idx}]"
            lbl_for = f"{for_rule.ref.clause_id} [forfeit_{f_idx}]"
            c_ref = z3.Implies(
                z3.And(exit_month >= r_start, exit_month < r_end),
                refund_ratio == _to_real(1.0),
            )
            c_for = z3.Implies(
                z3.And(exit_month >= f_start, exit_month < f_end),
                refund_ratio == _to_real(expected_after_forfeit),
            )
            s.assert_and_track(c_ref, lbl_ref)
            s.assert_and_track(c_for, lbl_for)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="DEPOSIT_REFUND_VS_FORFEITURE",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Exiting at Month {witness_m} expecting full deposit refund vs. "
                            f"{forfeit_ratio * 100:.0f}% deposit forfeiture"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([ref_rule.ref, for_rule.ref]),
                        z3_formal_proof=(
                            f"witness(exit_month == {witness_m}): "
                            f"refund_ratio == 1.0 AND refund_ratio == {expected_after_forfeit:.4f} -> UNSAT"
                        ),
                    )
                )

    # 3. NOTICE_PERIOD_CONFLICT
    notice_exit_rules = [r for r in ir.exit_rules if r.required_notice_days is not None]
    for i in range(len(notice_exit_rules)):
        for j in range(i + 1, len(notice_exit_rules)):
            r1 = notice_exit_rules[i]
            r2 = notice_exit_rules[j]
            d1 = int(r1.required_notice_days or 0)
            d2 = int(r2.required_notice_days or 0)
            if d1 == d2:
                continue

            s1, e1 = _rule_month_window(r1, lease_duration)
            s2, e2 = _rule_month_window(r2, lease_duration)
            overlap_start = max(s1, s2)
            overlap_end = min(e1, e2)
            if overlap_start >= overlap_end:
                continue

            # Order so low_rule has smaller required_notice_days
            if d1 < d2:
                low_rule, high_rule = r1, r2
                d_low, d_high = d1, d2
                low_win, high_win = (s1, e1), (s2, e2)
            else:
                low_rule, high_rule = r2, r1
                d_low, d_high = d2, d1
                low_win, high_win = (s2, e2), (s1, e1)

            witness_m = overlap_start
            s = z3.Solver()
            s.set(unsat_core=True)
            exit_month = z3.Int("exit_month")
            notice_days = z3.Int("notice_days")
            s.add(exit_month == witness_m)

            lbl_low = f"{low_rule.ref.clause_id} [notice_{d_low}d_{i}]"
            lbl_high = f"{high_rule.ref.clause_id} [notice_{d_high}d_{j}]"
            c_low = z3.Implies(
                z3.And(exit_month >= low_win[0], exit_month < low_win[1]),
                notice_days == d_low,
            )
            c_high = z3.Implies(
                z3.And(exit_month >= high_win[0], exit_month < high_win[1]),
                notice_days >= d_high,
            )
            s.assert_and_track(c_low, lbl_low)
            s.assert_and_track(c_high, lbl_high)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="NOTICE_PERIOD_CONFLICT",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Exiting at Month {witness_m} with {d_low} days' notice "
                            f"violates {d_high}-day requirement"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([low_rule.ref, high_rule.ref]),
                        z3_formal_proof=(
                            f"witness(exit_month == {witness_m}): "
                            f"notice_days == {d_low} AND notice_days >= {d_high} -> UNSAT"
                        ),
                    )
                )

    renewal_notice_rules = [r for r in ir.renewal_rules if r.opt_out_notice_days is not None]
    for i in range(len(renewal_notice_rules)):
        for j in range(i + 1, len(renewal_notice_rules)):
            r1 = renewal_notice_rules[i]
            r2 = renewal_notice_rules[j]
            d1 = int(r1.opt_out_notice_days or 0)
            d2 = int(r2.opt_out_notice_days or 0)
            if d1 == d2:
                continue

            low_rule, high_rule = (r1, r2) if d1 < d2 else (r2, r1)
            d_low, d_high = min(d1, d2), max(d1, d2)

            s = z3.Solver()
            s.set(unsat_core=True)
            notice_days = z3.Int("renewal_opt_out_notice_days")
            lbl_low = f"{low_rule.ref.clause_id} [opt_out_{d_low}d_{i}]"
            lbl_high = f"{high_rule.ref.clause_id} [opt_out_{d_high}d_{j}]"
            s.assert_and_track(notice_days == d_low, lbl_low)
            s.assert_and_track(notice_days >= d_high, lbl_high)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="NOTICE_PERIOD_CONFLICT",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Giving {d_low} days' renewal opt-out notice violates {d_high}-day requirement"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([low_rule.ref, high_rule.ref]),
                        z3_formal_proof=(
                            f"renewal_opt_out_notice_days == {d_low} "
                            f"AND renewal_opt_out_notice_days >= {d_high} -> UNSAT"
                        ),
                    )
                )

    # 4. RENT_ESCALATION_CAP_VIOLATION
    inc_rules = [r for r in ir.renewal_rules if r.rent_increase_percent is not None]
    cap_rules = [r for r in ir.renewal_rules if r.max_legal_or_agreed_increase_percent is not None]
    for i_idx, r_inc in enumerate(inc_rules):
        for c_idx, r_cap in enumerate(cap_rules):
            inc_val = float(r_inc.rent_increase_percent or 0.0)
            cap_val = float(r_cap.max_legal_or_agreed_increase_percent or 0.0)

            s = z3.Solver()
            s.set(unsat_core=True)
            inc = z3.Real("rent_increase_percent")
            lbl_inc = f"{r_inc.ref.clause_id} [rent_increase_{i_idx}]"
            lbl_cap = f"{r_cap.ref.clause_id} [rent_cap_{c_idx}]"
            s.assert_and_track(inc == _to_real(inc_val), lbl_inc)
            s.assert_and_track(inc <= _to_real(cap_val), lbl_cap)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="RENT_ESCALATION_CAP_VIOLATION",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Renewal rent escalation of {inc_val:.2f}% exceeds cap of {cap_val:.2f}%"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([r_inc.ref, r_cap.ref]),
                        z3_formal_proof=(
                            f"rent_increase_percent == {inc_val:.2f} "
                            f"AND rent_increase_percent <= {cap_val:.2f} -> UNSAT"
                        ),
                    )
                )

    # 5. LATE_FEE_CAP_VIOLATION
    rate_rules: List[Tuple[int, LatePaymentClause, float]] = []
    for idx, lp in enumerate(ir.late_payment_rules):
        rate = _daily_late_rate(lp, monthly_rent)
        if rate is not None and rate > 0:
            rate_rules.append((idx, lp, rate))

    cap_late_rules = [
        (idx, lp)
        for idx, lp in enumerate(ir.late_payment_rules)
        if lp.max_late_fee_cap is not None
    ]

    for r_idx, lp_rate, daily_rate in rate_rules:
        # A single self-capped clause defines min(raw_fee, cap), which is valid.
        if lp_rate.max_late_fee_cap is not None:
            continue
        grace = max(0, int(lp_rate.grace_period_days or 0))
        if DEFAULT_LATE_WINDOW_DAYS <= grace:
            continue
        for c_idx, lp_cap in cap_late_rules:
            if r_idx == c_idx:
                continue
            cap_val = float(lp_cap.max_late_fee_cap or 0.0)
            witness_days = DEFAULT_LATE_WINDOW_DAYS

            s = z3.Solver()
            s.set(unsat_core=True)
            late_d = z3.Int("late_days")
            accrued_fee = z3.Real("accrued_fee")
            s.add(late_d == witness_days)

            lbl_rate = f"{lp_rate.ref.clause_id} [daily_late_fee_{r_idx}]"
            lbl_cap = f"{lp_cap.ref.clause_id} [late_fee_cap_{c_idx}]"
            c_rate = accrued_fee == _to_real(daily_rate) * z3.ToReal(late_d - grace)
            c_cap = accrued_fee <= _to_real(cap_val)
            s.assert_and_track(c_rate, lbl_rate)
            s.assert_and_track(c_cap, lbl_cap)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                total_30 = daily_rate * (witness_days - grace)
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="LATE_FEE_CAP_VIOLATION",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Paying {witness_days} days late accrues {currency} {total_30:,.2f}, "
                            f"exceeding cap of {currency} {cap_val:,.2f}"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([lp_rate.ref, lp_cap.ref]),
                        z3_formal_proof=(
                            f"witness(late_days == {witness_days}): "
                            f"accrued_fee == {daily_rate:.2f} * ({witness_days} - {grace}) "
                            f"AND accrued_fee <= {cap_val:.2f} -> UNSAT"
                        ),
                    )
                )

    # Detect contradictory max_late_fee_cap values across two separate clauses
    for i in range(len(cap_late_rules)):
        for j in range(i + 1, len(cap_late_rules)):
            idx1, lp1 = cap_late_rules[i]
            idx2, lp2 = cap_late_rules[j]
            cap1 = float(lp1.max_late_fee_cap or 0.0)
            cap2 = float(lp2.max_late_fee_cap or 0.0)
            if abs(cap1 - cap2) <= 1e-9:
                continue

            s = z3.Solver()
            s.set(unsat_core=True)
            cap_var = z3.Real("max_late_fee_cap")
            lbl1 = f"{lp1.ref.clause_id} [late_fee_cap_{idx1}]"
            lbl2 = f"{lp2.ref.clause_id} [late_fee_cap_{idx2}]"
            s.assert_and_track(cap_var == _to_real(cap1), lbl1)
            s.assert_and_track(cap_var == _to_real(cap2), lbl2)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="LATE_FEE_CAP_VIOLATION",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Contradictory late fee caps: {currency} {cap1:,.2f} vs. "
                            f"{currency} {cap2:,.2f}"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([lp1.ref, lp2.ref]),
                        z3_formal_proof=(
                            f"max_late_fee_cap == {cap1:.2f} AND max_late_fee_cap == {cap2:.2f} -> UNSAT"
                        ),
                    )
                )

    # Also detect contradictory daily late fee rates across separate clauses
    for i in range(len(rate_rules)):
        for j in range(i + 1, len(rate_rules)):
            idx1, lp1, rate1 = rate_rules[i]
            idx2, lp2, rate2 = rate_rules[j]
            if abs(rate1 - rate2) < 1e-9:
                continue

            s = z3.Solver()
            s.set(unsat_core=True)
            daily_var = z3.Real("daily_late_rate")
            lbl1 = f"{lp1.ref.clause_id} [daily_rate_{idx1}]"
            lbl2 = f"{lp2.ref.clause_id} [daily_rate_{idx2}]"
            s.assert_and_track(daily_var == _to_real(rate1), lbl1)
            s.assert_and_track(daily_var == _to_real(rate2), lbl2)

            if s.check() == z3.unsat:
                core_labels = [str(c) for c in s.unsat_core()]
                findings.append(
                    ConflictFinding(
                        conflict_id=next_id(),
                        conflict_type="LATE_FEE_CAP_VIOLATION",
                        severity="CRITICAL",
                        witness_scenario=(
                            f"Contradictory daily late fee rates: {currency} {rate1:,.2f}/day vs. "
                            f"{currency} {rate2:,.2f}/day"
                        ),
                        unsat_core_labels=core_labels,
                        involved_clauses=_dedup_clauses([lp1.ref, lp2.ref]),
                        z3_formal_proof=(
                            f"daily_late_rate == {rate1:.2f} AND daily_late_rate == {rate2:.2f} -> UNSAT"
                        ),
                    )
                )

    return findings


def find_worst_case_traps(
    ir: TenancyContractIR, has_conflicts: bool = False
) -> List[TrapFinding]:
    """Mode B: Synthesize worst-case financial exposure using non-contradictory Z3 Optimize."""
    lease_duration, monthly_rent, deposit_months, currency = _extract_base_terms(ir)
    initial_deposit = monthly_rent * deposit_months

    opt = z3.Optimize()
    m = z3.Int("exit_month")
    late_d = z3.Int("late_days")
    opt.add(m >= 1, m <= lease_duration)
    opt.add(late_d >= 0, late_d <= DEFAULT_LATE_WINDOW_DAYS)

    zero_real = _to_real(0.0)
    penalty_exprs: List[z3.ArithRef] = []
    forfeit_exprs: List[z3.ArithRef] = []
    late_exprs: List[z3.ArithRef] = []
    involved_financial_clauses: List[ClauseRef] = []

    for rule in ir.exit_rules:
        f_start, f_end = _financial_month_window(rule, lease_duration)
        in_fin_window = z3.And(m >= f_start, m < f_end)

        if rule.penalty_in_rent_months is not None and rule.penalty_in_rent_months > 0:
            pen_amt = float(rule.penalty_in_rent_months) * monthly_rent
            penalty_exprs.append(z3.If(in_fin_window, _to_real(pen_amt), zero_real))
            involved_financial_clauses.append(rule.ref)

        if rule.forfeit_deposit_ratio is not None and rule.forfeit_deposit_ratio > 0:
            ratio = min(1.0, max(0.0, float(rule.forfeit_deposit_ratio)))
            forf_amt = ratio * initial_deposit
            forfeit_exprs.append(z3.If(in_fin_window, _to_real(forf_amt), zero_real))
            involved_financial_clauses.append(rule.ref)

    has_uncapped_late_fee = False
    for lp in ir.late_payment_rules:
        rate = _daily_late_rate(lp, monthly_rent)
        if rate is None or rate <= 0:
            continue
        if lp.max_late_fee_cap is None:
            has_uncapped_late_fee = True
        grace = max(0, int(lp.grace_period_days or 0))
        chargeable = z3.If(late_d > grace, z3.ToReal(late_d - grace), zero_real)
        raw_fee = _to_real(rate) * chargeable
        if lp.max_late_fee_cap is not None:
            cap_val = _to_real(max(0.0, float(lp.max_late_fee_cap)))
            capped_fee = z3.If(raw_fee > cap_val, cap_val, raw_fee)
            late_exprs.append(capped_fee)
        else:
            late_exprs.append(raw_fee)
        involved_financial_clauses.append(lp.ref)

    max_penalty_expr = _max_z3_expr(penalty_exprs, zero_real)
    max_forfeit_expr = _max_z3_expr(forfeit_exprs, zero_real)
    max_late_fee_expr = _max_z3_expr(late_exprs, zero_real)
    total_loss_expr = max_penalty_expr + max_forfeit_expr + max_late_fee_expr

    opt.maximize(total_loss_expr)
    traps: List[TrapFinding] = []
    trap_counter = 0

    def next_trap_id() -> str:
        nonlocal trap_counter
        trap_counter += 1
        return f"TRAP-{trap_counter:02d}"

    if opt.check() == z3.sat:
        model = opt.model()
        worst_m = int(model.eval(m, model_completion=True).as_long())
        worst_late_d = int(model.eval(late_d, model_completion=True).as_long())
        worst_penalty = z3_real_to_float(model.eval(max_penalty_expr, model_completion=True))
        worst_forfeit = z3_real_to_float(model.eval(max_forfeit_expr, model_completion=True))
        worst_late_fee = z3_real_to_float(model.eval(max_late_fee_expr, model_completion=True))
        total_loss = z3_real_to_float(model.eval(total_loss_expr, model_completion=True))

        is_genuine_trap = total_loss > 0 and (
            has_conflicts
            or worst_forfeit > 0
            or (monthly_rent > 0 and worst_penalty > monthly_rent)
            or has_uncapped_late_fee
            or (monthly_rent == 0 and total_loss > 0)
        )

        if is_genuine_trap:
            traps.append(
                TrapFinding(
                    trap_id=next_trap_id(),
                    title="Worst-Case Early Exit & Late Payment Exposure",
                    worst_case_month=worst_m,
                    worst_case_late_days=worst_late_d,
                    calculated_loss=round(total_loss, 2),
                    currency=currency,
                    explanation_formula=(
                        f"Max Loss at Month {worst_m}, Late {worst_late_d}d = "
                        f"Penalty ({currency} {worst_penalty:,.2f}) + "
                        f"Forfeited Deposit ({currency} {worst_forfeit:,.2f}) + "
                        f"Late Fee ({currency} {worst_late_fee:,.2f}) = "
                        f"{currency} {total_loss:,.2f}"
                    ),
                    involved_clauses=_dedup_clauses(involved_financial_clauses),
                )
            )

    # Check for hidden auto-renewal & escalation traps
    for ren in ir.renewal_rules:
        if ren.auto_renew is not True:
            continue
        inc_pct = float(ren.rent_increase_percent or 0.0)
        opt_out = ren.opt_out_notice_days
        is_renewal_trap = (opt_out is None) or (opt_out >= 60) or (inc_pct > 0)
        if not is_renewal_trap:
            continue

        if inc_pct > 0 and monthly_rent > 0:
            renewal_loss = round(monthly_rent * (inc_pct / 100.0) * lease_duration, 2)
            formula = (
                f"Auto-renewal escalation: {monthly_rent:,.2f} * {inc_pct:.2f}% * "
                f"{lease_duration} months = {currency} {renewal_loss:,.2f}"
            )
        else:
            renewal_loss = round(monthly_rent * lease_duration, 2)
            formula = (
                f"Auto-renewal lock-in exposure ({opt_out if opt_out is not None else 'unspecified'}d opt-out): "
                f"{monthly_rent:,.2f} * {lease_duration} months = {currency} {renewal_loss:,.2f}"
            )

        traps.append(
            TrapFinding(
                trap_id=next_trap_id(),
                title="Auto-Renewal & Rent Escalation Trap",
                worst_case_month=lease_duration,
                worst_case_late_days=0,
                calculated_loss=renewal_loss,
                currency=currency,
                explanation_formula=formula,
                involved_clauses=[ren.ref],
            )
        )

    return traps


def simulate_what_if(
    ir: TenancyContractIR, exit_month: int, notice_days: int, late_days: int
) -> WhatIfResult:
    """Mode C: Deterministic What-If financial simulation (0 LLM tokens, crash-safe)."""
    lease_duration, monthly_rent, deposit_months, _ = _extract_base_terms(ir)
    initial_deposit = round(monthly_rent * deposit_months, 2)

    triggered: List[ClauseRef] = []
    max_penalty = 0.0
    max_forfeit = 0.0

    active_breaks: List[ExitRuleClause] = []
    active_locks: List[ExitRuleClause] = []
    active_refunds: List[ExitRuleClause] = []
    active_forfeits: List[ExitRuleClause] = []
    active_notice_days: set[int] = set()

    for rule in ir.exit_rules:
        start, end = _rule_month_window(rule, lease_duration)
        f_start, f_end = _financial_month_window(rule, lease_duration)
        in_rule_window = start <= exit_month < end
        in_fin_window = f_start <= exit_month < f_end

        if not in_rule_window and not in_fin_window:
            continue

        if in_rule_window:
            triggered.append(rule.ref)
            if rule.allow_termination is True:
                active_breaks.append(rule)
            if rule.allow_termination is False:
                active_locks.append(rule)
            if rule.deposit_refundable_if_conditions_met is True:
                active_refunds.append(rule)
            if rule.required_notice_days is not None:
                active_notice_days.add(int(rule.required_notice_days))

        if in_fin_window:
            triggered.append(rule.ref)
            if rule.penalty_in_rent_months is not None and rule.penalty_in_rent_months > 0:
                pen = float(rule.penalty_in_rent_months) * monthly_rent
                if pen > max_penalty:
                    max_penalty = pen

            if rule.forfeit_deposit_ratio is not None and rule.forfeit_deposit_ratio > 0:
                active_forfeits.append(rule)
                ratio = min(1.0, max(0.0, float(rule.forfeit_deposit_ratio)))
                forf = ratio * initial_deposit
                if forf > max_forfeit:
                    max_forfeit = forf

    explicit_caps = [
        (idx, lp, max(0.0, float(lp.max_late_fee_cap)))
        for idx, lp in enumerate(ir.late_payment_rules)
        if lp.max_late_fee_cap is not None
    ]
    distinct_caps = {round(cap, 6) for _, _, cap in explicit_caps}

    max_late_fee = 0.0
    active_daily_rates: List[float] = []
    uncapped_fee_exceeds_other_cap = False
    for idx, lp in enumerate(ir.late_payment_rules):
        rate = _daily_late_rate(lp, monthly_rent)
        if rate is None or rate <= 0:
            continue
        active_daily_rates.append(rate)
        grace = max(0, int(lp.grace_period_days or 0))
        if late_days > grace:
            triggered.append(lp.ref)
            raw_fee = rate * (late_days - grace)
            if lp.max_late_fee_cap is not None:
                cap_val = max(0.0, float(lp.max_late_fee_cap))
                fee = min(raw_fee, cap_val)
            else:
                fee = raw_fee
                for other_idx, other_lp, other_cap in explicit_caps:
                    if other_idx != idx and raw_fee > other_cap:
                        uncapped_fee_exceeds_other_cap = True
                        triggered.append(other_lp.ref)
            if fee > max_late_fee:
                max_late_fee = fee

    late_cap_violated = uncapped_fee_exceeds_other_cap or (len(distinct_caps) > 1)

    # Determine legality of termination at (exit_month, notice_days)
    if active_locks:
        can_terminate_legally = False
    elif exit_month >= lease_duration:
        if active_notice_days:
            can_terminate_legally = notice_days >= max(active_notice_days)
        else:
            can_terminate_legally = True
    elif active_breaks:
        required_days = [
            int(b.required_notice_days)
            for b in active_breaks
            if b.required_notice_days is not None
        ]
        if active_notice_days:
            required_days.extend(active_notice_days)
        can_terminate_legally = (
            True if not required_days else notice_days >= max(required_days)
        )
    else:
        can_terminate_legally = False

    has_conflicting_rules = bool(
        (active_breaks and active_locks)
        or (active_refunds and active_forfeits)
        or (len(active_notice_days) > 1)
        or late_cap_violated
        or (len({round(r, 6) for r in active_daily_rates}) > 1)
    )

    early_exit_penalty = round(max_penalty, 2)
    forfeited_deposit = round(min(initial_deposit, max_forfeit), 2)
    late_fee = round(max_late_fee, 2)
    net_deposit_refund = round(max(0.0, initial_deposit - forfeited_deposit), 2)
    total_financial_loss = round(early_exit_penalty + forfeited_deposit + late_fee, 2)

    return WhatIfResult(
        exit_month=exit_month,
        notice_days=notice_days,
        late_days=late_days,
        can_terminate_legally=can_terminate_legally,
        has_conflicting_rules=has_conflicting_rules,
        initial_deposit=initial_deposit,
        early_exit_penalty=early_exit_penalty,
        forfeited_deposit=forfeited_deposit,
        late_fee=late_fee,
        net_deposit_refund=net_deposit_refund,
        total_financial_loss=total_financial_loss,
        triggered_clauses=_dedup_clauses(triggered),
    )


def verify_contract(ir: TenancyContractIR) -> VerificationReport:
    """Run full Mode A conflict detection + Mode B worst-case trap synthesis."""
    t_start = time.perf_counter()

    conflicts = detect_conflicts(ir)
    traps = find_worst_case_traps(ir, has_conflicts=bool(conflicts))

    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 3)

    if conflicts:
        status = "CRITICAL_CONFLICT"
    elif traps or ir.unverified_ambiguous_clauses:
        status = "FINANCIAL_TRAP_WARNING"
    else:
        status = "VERIFIED_CLEAN"

    return VerificationReport(
        status=status,
        conflicts=conflicts,
        worst_case_traps=traps,
        ambiguous_clauses=list(ir.unverified_ambiguous_clauses),
        z3_solve_time_ms=elapsed_ms,
    )


def extract_minimal_unsat_core(
    ir: TenancyContractIR,
    exit_month_val: int,
) -> Tuple[bool, List[str], List[ClauseRef]]:
    """Compile all active contract constraints into one joint Z3 Solver with core minimization.

    Demonstrates Z3's formal traceability value across interacting clauses: non-conflicting
    distractor clauses (e.g., valid capped late fees or compliant renewal terms) are tracked
    simultaneously alongside conflicting clauses, and `core.minimize=True` isolates strictly a
    minimal unsatisfiable subset of `ClauseRef` citations.
    """
    lease_duration, monthly_rent, _, _ = _extract_base_terms(ir)
    s = z3.Solver()
    s.set(unsat_core=True)
    s.set("core.minimize", True)

    exit_month = z3.Int("exit_month")
    can_terminate = z3.Bool("can_terminate")
    notice_days = z3.Int("notice_days")
    refund_ratio = z3.Real("refund_ratio")
    rent_inc = z3.Real("rent_increase_percent")
    late_fee_30d = z3.Real("late_fee_30d")

    s.add(exit_month == int(exit_month_val))
    s.add(notice_days >= 0)
    s.add(refund_ratio >= _to_real(0.0), refund_ratio <= _to_real(1.0))

    label_to_ref: Dict[str, ClauseRef] = {}
    track_idx = 0

    def track(expr: z3.ExprRef, ref: ClauseRef, tag: str) -> None:
        nonlocal track_idx
        track_idx += 1
        lbl = f"{ref.clause_id} [{tag}_{track_idx}]"
        label_to_ref[lbl] = ref
        s.assert_and_track(expr, lbl)

    for rule in ir.exit_rules:
        r_start, r_end = _rule_month_window(rule, lease_duration)
        in_win = z3.And(exit_month >= r_start, exit_month < r_end)
        if rule.allow_termination is True:
            track(z3.Implies(in_win, can_terminate == True), rule.ref, "allow_exit")  # noqa: E712
        elif rule.allow_termination is False:
            track(z3.Implies(in_win, can_terminate == False), rule.ref, "lock_in")  # noqa: E712

        if rule.deposit_refundable_if_conditions_met is True:
            track(z3.Implies(in_win, refund_ratio == _to_real(1.0)), rule.ref, "refund")

        if rule.forfeit_deposit_ratio is not None and rule.forfeit_deposit_ratio > 0:
            forfeit_ratio = min(1.0, max(0.0, float(rule.forfeit_deposit_ratio)))
            track(
                z3.Implies(in_win, refund_ratio == _to_real(1.0 - forfeit_ratio)),
                rule.ref,
                "forfeit",
            )

        if rule.required_notice_days is not None:
            req_d = int(rule.required_notice_days)
            if rule.allow_termination is True:
                track(z3.Implies(in_win, notice_days == req_d), rule.ref, f"notice_{req_d}d")
            else:
                track(z3.Implies(in_win, notice_days >= req_d), rule.ref, f"min_notice_{req_d}d")

    for ren in ir.renewal_rules:
        if ren.rent_increase_percent is not None:
            track(rent_inc == _to_real(float(ren.rent_increase_percent)), ren.ref, "rent_inc")
        if ren.max_legal_or_agreed_increase_percent is not None:
            track(
                rent_inc <= _to_real(float(ren.max_legal_or_agreed_increase_percent)),
                ren.ref,
                "rent_cap",
            )

    for lp in ir.late_payment_rules:
        rate = _daily_late_rate(lp, monthly_rent)
        grace = max(0, int(lp.grace_period_days or 0))
        chargeable = max(0, DEFAULT_LATE_WINDOW_DAYS - grace)
        if rate is not None and rate > 0 and chargeable > 0:
            projected = rate * chargeable
            if lp.max_late_fee_cap is not None:
                projected = min(projected, max(0.0, float(lp.max_late_fee_cap)))
            track(late_fee_30d == _to_real(projected), lp.ref, "late_fee")
        elif lp.max_late_fee_cap is not None:
            track(
                late_fee_30d <= _to_real(max(0.0, float(lp.max_late_fee_cap))),
                lp.ref,
                "late_cap",
            )

    if s.check() != z3.unsat:
        return False, [], []

    core_labels = [str(c) for c in s.unsat_core()]
    involved = _dedup_clauses([label_to_ref[lbl] for lbl in core_labels if lbl in label_to_ref])
    return True, core_labels, involved
