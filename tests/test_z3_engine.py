"""Comprehensive unit tests for Layer 3 Deterministic Z3 Engine (Modes A, B, and C)."""

import z3

from src.schemas import (
    ClauseRef,
    ExitRuleClause,
    LatePaymentClause,
    RenewalClause,
    TenancyContractIR,
    TermClause,
)
from src.z3_engine import (
    detect_conflicts,
    extract_minimal_unsat_core,
    simulate_what_if,
    verify_contract,
    z3_real_to_float,
)


def _ref(cid: str, page: int = 1, quote: str = "sample quote") -> ClauseRef:
    return ClauseRef(clause_id=cid, page_number=page, quote=quote)


def _base_term(rent: float = 15000.0, duration: int = 12, deposit_months: float = 2.0) -> TermClause:
    return TermClause(
        ref=_ref("Clause 1.1", 1, f"Term {duration} months at HKD {rent}/month"),
        lease_duration_months=duration,
        monthly_rent=rent,
        currency="HKD",
        security_deposit_months=deposit_months,
    )


def test_conflict_lock_in_vs_break_clause() -> None:
    ir = TenancyContractIR(
        contract_title="Lock-in vs Break Test",
        terms=[_base_term()],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.1", 2, "No termination permitted before month 12."),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Tenant may break lease from month 6."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
            ),
        ],
    )
    conflicts = detect_conflicts(ir)
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.conflict_type == "LOCK_IN_VS_BREAK_CLAUSE"
    assert c.severity == "CRITICAL"
    assert len(c.unsat_core_labels) == 2
    assert {ref.clause_id for ref in c.involved_clauses} == {"Clause 4.1", "Clause 4.2"}
    assert "UNSAT" in c.z3_formal_proof


def test_conflict_deposit_refund_vs_forfeiture() -> None:
    ir = TenancyContractIR(
        contract_title="Deposit Refund vs Forfeiture Test",
        terms=[_base_term()],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 5.1", 2, "Security deposit is fully refundable upon notice."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                deposit_refundable_if_conditions_met=True,
            ),
            ExitRuleClause(
                ref=_ref("Addendum A", 4, "Early termination forfeits 100% of deposit."),
                rule_type="deposit_forfeiture",
                applies_before_month=12,
                forfeit_deposit_ratio=1.0,
            ),
        ],
    )
    conflicts = detect_conflicts(ir)
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.conflict_type == "DEPOSIT_REFUND_VS_FORFEITURE"
    assert len(c.unsat_core_labels) == 2
    assert {ref.clause_id for ref in c.involved_clauses} == {"Clause 5.1", "Addendum A"}
    assert "UNSAT" in c.z3_formal_proof


def test_conflict_notice_period() -> None:
    ir = TenancyContractIR(
        contract_title="Notice Period Conflict Test",
        terms=[_base_term()],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Break clause requires 30 days notice."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
            ),
            ExitRuleClause(
                ref=_ref("Addendum B", 5, "All terminations require 60 days notice."),
                rule_type="early_exit_penalty",
                applies_before_month=12,
                required_notice_days=60,
            ),
        ],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause 8.1", 3, "Renewal opt-out notice is 30 days."),
                auto_renew=True,
                opt_out_notice_days=30,
            ),
            RenewalClause(
                ref=_ref("Addendum C", 5, "Renewal opt-out notice is 90 days."),
                auto_renew=True,
                opt_out_notice_days=90,
            ),
        ],
    )
    conflicts = detect_conflicts(ir)
    assert len(conflicts) == 2
    assert all(c.conflict_type == "NOTICE_PERIOD_CONFLICT" for c in conflicts)
    assert all(len(c.unsat_core_labels) == 2 for c in conflicts)
    all_cids = {ref.clause_id for c in conflicts for ref in c.involved_clauses}
    assert all_cids == {"Clause 4.2", "Addendum B", "Clause 8.1", "Addendum C"}


def test_conflict_rent_escalation_cap_violation() -> None:
    ir = TenancyContractIR(
        contract_title="Rent Escalation Cap Violation Test",
        terms=[_base_term()],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause 9.1", 3, "Rent increases 15% on renewal, capped at 10%."),
                auto_renew=False,
                rent_increase_percent=15.0,
                max_legal_or_agreed_increase_percent=10.0,
            )
        ],
    )
    conflicts = detect_conflicts(ir)
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.conflict_type == "RENT_ESCALATION_CAP_VIOLATION"
    assert len(c.unsat_core_labels) == 2
    assert [ref.clause_id for ref in c.involved_clauses] == ["Clause 9.1"]
    assert "UNSAT" in c.z3_formal_proof


def test_conflict_rent_escalation_cap_violation_cross_clause() -> None:
    ir = TenancyContractIR(
        contract_title="Cross-Clause Rent Escalation Cap Violation Test",
        terms=[_base_term()],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause 9.1", 3, "Annual renewal increases rent by 15%."),
                auto_renew=True,
                rent_increase_percent=15.0,
            ),
            RenewalClause(
                ref=_ref("Addendum B", 5, "Maximum agreed rent escalation is 10%."),
                max_legal_or_agreed_increase_percent=10.0,
            ),
        ],
    )
    conflicts = detect_conflicts(ir)
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.conflict_type == "RENT_ESCALATION_CAP_VIOLATION"
    assert len(c.unsat_core_labels) == 2
    assert {(ref.clause_id, ref.page_number) for ref in c.involved_clauses} == {
        ("Clause 9.1", 3),
        ("Addendum B", 5),
    }
    assert "UNSAT" in c.z3_formal_proof


def test_conflict_late_fee_cap_violation() -> None:
    # Sub-case A: Uncapped daily fee in Clause 6.1 exceeds separate cap in Addendum D
    ir_cross = TenancyContractIR(
        contract_title="Cross-Clause Late Fee Cap Violation Test",
        terms=[_base_term()],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 6.1", 2, "HKD 500/day after 3 grace days."),
                grace_period_days=3,
                daily_late_fee_amount=500.0,
            ),
            LatePaymentClause(
                ref=_ref("Addendum D", 5, "Total late fee shall not exceed HKD 3,000."),
                max_late_fee_cap=3000.0,
            ),
        ],
    )
    conflicts_cross = detect_conflicts(ir_cross)
    assert len(conflicts_cross) == 1
    c_cross = conflicts_cross[0]
    assert c_cross.conflict_type == "LATE_FEE_CAP_VIOLATION"
    assert len(c_cross.unsat_core_labels) == 2
    assert {ref.clause_id for ref in c_cross.involved_clauses} == {"Clause 6.1", "Addendum D"}
    assert "UNSAT" in c_cross.z3_formal_proof

    sim_cross = simulate_what_if(ir_cross, exit_month=12, notice_days=30, late_days=20)
    assert sim_cross.has_conflicting_rules is True

    # Sub-case B: Two separate clauses define contradictory caps
    ir_caps = TenancyContractIR(
        contract_title="Contradictory Late Fee Caps Test",
        terms=[_base_term()],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 6.1", 2, "Late fees capped at HKD 2,000."),
                max_late_fee_cap=2000.0,
            ),
            LatePaymentClause(
                ref=_ref("Addendum E", 5, "Late fees capped at HKD 5,000."),
                max_late_fee_cap=5000.0,
            ),
        ],
    )
    conflicts_caps = detect_conflicts(ir_caps)
    assert len(conflicts_caps) == 1
    c_caps = conflicts_caps[0]
    assert c_caps.conflict_type == "LATE_FEE_CAP_VIOLATION"
    assert len(c_caps.unsat_core_labels) == 2
    assert {ref.clause_id for ref in c_caps.involved_clauses} == {"Clause 6.1", "Addendum E"}
    assert "UNSAT" in c_caps.z3_formal_proof


def test_single_self_capped_late_fee_no_conflict() -> None:
    ir = TenancyContractIR(
        contract_title="Valid Self-Capped Late Fee Contract",
        terms=[_base_term()],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 6.1", 2, "HKD 500/day after 3 grace days, capped at HKD 3,000."),
                grace_period_days=3,
                daily_late_fee_amount=500.0,
                max_late_fee_cap=3000.0,
            )
        ],
    )
    assert detect_conflicts(ir) == []
    report = verify_contract(ir)
    assert report.status == "VERIFIED_CLEAN"

    sim = simulate_what_if(ir, exit_month=12, notice_days=30, late_days=20)
    assert sim.late_fee == 3000.0
    assert sim.has_conflicting_rules is False


def test_clean_contract_verified_clean_zero_false_positives() -> None:
    ir = TenancyContractIR(
        contract_title="Fair Standard Residential Tenancy",
        terms=[_base_term(rent=18000.0, duration=12, deposit_months=2.0)],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.1", 2, "Lock-in applies before Month 6."),
                rule_type="lock_in",
                applies_before_month=6,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Break clause allowed from Month 6 with 30 days notice."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
                penalty_in_rent_months=1.0,
                deposit_refundable_if_conditions_met=True,
            ),
        ],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause 8.1", 3, "Optional renewal capped at 10%; agreed increase 5%."),
                auto_renew=False,
                opt_out_notice_days=30,
                rent_increase_percent=5.0,
                max_legal_or_agreed_increase_percent=10.0,
            )
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 6.1", 2, "HKD 100/day after 5 grace days, max cap HKD 3,000."),
                grace_period_days=5,
                daily_late_fee_amount=100.0,
                max_late_fee_cap=3000.0,
            )
        ],
    )
    report = verify_contract(ir)
    assert report.status == "VERIFIED_CLEAN"
    assert len(report.conflicts) == 0
    assert len(report.worst_case_traps) == 0
    assert len(report.ambiguous_clauses) == 0
    assert report.z3_solve_time_ms >= 0.0


def test_conflicting_contract_optimize_no_crash() -> None:
    """Mode B Optimize MUST NOT crash when Mode A finds UNSAT conflicts."""
    ir = TenancyContractIR(
        contract_title="Conflicting Break & Forfeiture Lease",
        terms=[_base_term(rent=15000.0, duration=12, deposit_months=2.0)],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.1", 2, "Lock-in for first 12 months."),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Break from month 6 with 1 month penalty and deposit refund."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
                penalty_in_rent_months=1.0,
                deposit_refundable_if_conditions_met=True,
            ),
            ExitRuleClause(
                ref=_ref("Addendum A", 4, "Early exit before month 12 forfeits 100% of deposit."),
                rule_type="deposit_forfeiture",
                applies_before_month=12,
                forfeit_deposit_ratio=1.0,
            ),
        ],
    )

    report = verify_contract(ir)
    assert report.status == "CRITICAL_CONFLICT"
    conflict_types = {c.conflict_type for c in report.conflicts}
    assert "LOCK_IN_VS_BREAK_CLAUSE" in conflict_types
    assert "DEPOSIT_REFUND_VS_FORFEITURE" in conflict_types

    assert len(report.worst_case_traps) >= 1
    trap = report.worst_case_traps[0]
    assert isinstance(trap.calculated_loss, float)
    # 1 month rent penalty (15,000) + 100% deposit forfeiture (30,000) = 45,000.0
    assert trap.calculated_loss == 45000.0


def test_ambiguous_clause_sets_warning_status() -> None:
    ir = TenancyContractIR(
        contract_title="Ambiguous Clause Contract",
        terms=[_base_term()],
        unverified_ambiguous_clauses=[
            _ref("Clause 11.3", 4, "Landlord may charge reasonable administrative fees.")
        ],
    )
    report = verify_contract(ir)
    assert report.status == "FINANCIAL_TRAP_WARNING"
    assert len(report.conflicts) == 0
    assert len(report.ambiguous_clauses) == 1
    assert report.ambiguous_clauses[0].clause_id == "Clause 11.3"


def test_simulate_what_if_boundaries() -> None:
    ir = TenancyContractIR(
        contract_title="What-If Boundary Contract",
        terms=[_base_term(rent=15000.0, duration=12, deposit_months=2.0)],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.1", 2, "Lock-in before month 6."),
                rule_type="lock_in",
                applies_before_month=6,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Break clause from month 6 with 30 days notice & 1m penalty."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
                penalty_in_rent_months=1.0,
            ),
            ExitRuleClause(
                ref=_ref("Clause 5.2", 3, "Exit before month 12 forfeits 50% deposit."),
                rule_type="deposit_forfeiture",
                applies_before_month=12,
                forfeit_deposit_ratio=0.5,
            ),
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 6.1", 3, "HKD 200/day after 3 grace days, cap HKD 2,000."),
                grace_period_days=3,
                daily_late_fee_amount=200.0,
                max_late_fee_cap=2000.0,
            )
        ],
    )

    # Month 3: blocked by lock-in, 50% deposit forfeited, 3 days late (within grace -> 0 fee)
    res_lock = simulate_what_if(ir, exit_month=3, notice_days=30, late_days=3)
    assert res_lock.can_terminate_legally is False
    assert res_lock.initial_deposit == 30000.0
    assert res_lock.early_exit_penalty == 0.0
    assert res_lock.forfeited_deposit == 15000.0
    assert res_lock.late_fee == 0.0
    assert res_lock.net_deposit_refund == 15000.0
    assert res_lock.total_financial_loss == 15000.0

    # Month 6 with 30d notice & 10d late: break clause active, 10-3=7 days -> 1400 late fee
    res_break = simulate_what_if(ir, exit_month=6, notice_days=30, late_days=10)
    assert res_break.can_terminate_legally is True
    assert res_break.early_exit_penalty == 15000.0
    assert res_break.forfeited_deposit == 15000.0
    assert res_break.late_fee == 1400.0
    assert res_break.net_deposit_refund == 15000.0
    assert res_break.total_financial_loss == 31400.0

    # Month 6 with insufficient notice (10d < 30d required) cannot terminate legally
    res_short_notice = simulate_what_if(ir, exit_month=6, notice_days=10, late_days=0)
    assert res_short_notice.can_terminate_legally is False

    # Month 12 with 20d late: lease end, no early exit penalty/forfeit, late fee capped at 2000
    res_end = simulate_what_if(ir, exit_month=12, notice_days=30, late_days=20)
    assert res_end.can_terminate_legally is True
    assert res_end.has_conflicting_rules is False
    assert res_end.early_exit_penalty == 0.0
    assert res_end.forfeited_deposit == 0.0
    assert res_end.late_fee == 2000.0
    assert res_end.net_deposit_refund == 30000.0
    assert res_end.total_financial_loss == 2000.0


def test_missing_optional_fields_handled_safely() -> None:
    ir = TenancyContractIR(contract_title="Minimal Incomplete Contract")
    report = verify_contract(ir)
    assert report.status == "VERIFIED_CLEAN"
    assert report.conflicts == []
    assert report.worst_case_traps == []

    sim = simulate_what_if(ir, exit_month=6, notice_days=0, late_days=5)
    assert sim.initial_deposit == 0.0
    assert sim.total_financial_loss == 0.0


def test_z3_real_to_float_variants() -> None:
    s = z3.Solver()
    x = z3.Real("x")
    y = z3.Int("y")
    s.add(x == z3.RealVal("3/2"), y == 7)
    assert s.check() == z3.sat
    m = s.model()
    assert z3_real_to_float(m.eval(x, model_completion=True)) == 1.5
    assert z3_real_to_float(m.eval(y, model_completion=True)) == 7.0


def test_joint_minimal_unsat_core_isolates_guilty_clauses_among_five_clauses() -> None:
    """B3: Joint Z3 Solver + core.minimize isolates strictly the conflicting subset among 5 clauses."""
    ir = TenancyContractIR(
        contract_title="5-Clause Multi-Variable Interaction Test",
        terms=[_base_term(rent=18000.0, duration=12, deposit_months=2.0)],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.1", 2, "Strict lock-in before Month 12."),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Break clause from Month 6 with 30 days notice & 100% refund."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
                deposit_refundable_if_conditions_met=True,
            ),
            ExitRuleClause(
                ref=_ref("Addendum A", 4, "Leaving before Month 12 forfeits 100% deposit & requires 60 days."),
                rule_type="deposit_forfeiture",
                applies_before_month=12,
                required_notice_days=60,
                forfeit_deposit_ratio=1.0,
            ),
        ],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause 9.1", 3, "Optional renewal capped at 5%; rent hike fixed at 3%."),
                auto_renew=False,
                rent_increase_percent=3.0,
                max_legal_or_agreed_increase_percent=5.0,
            )
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 6.1", 2, "HKD 150/day late fee capped at HKD 2,000."),
                grace_period_days=5,
                daily_late_fee_amount=150.0,
                max_late_fee_cap=2000.0,
            )
        ],
    )

    is_unsat, core_labels, involved = extract_minimal_unsat_core(ir, exit_month_val=6)
    assert is_unsat is True
    assert len(core_labels) == 2
    involved_ids = {ref.clause_id for ref in involved}
    assert len(involved_ids) == 2
    assert involved_ids.issubset({"Clause 4.1", "Clause 4.2", "Addendum A"})
    # Harmless distractors must NEVER be blamed in the minimal UNSAT core
    assert "Clause 6.1" not in involved_ids
    assert "Clause 9.1" not in involved_ids


def test_three_clause_transitive_interaction_pairwise_sat_joint_unsat() -> None:
    """B3: 3 interacting clauses + 2 distractors where every pair is SAT, yet the 3-way joint core is UNSAT."""
    exit_month = z3.Int("exit_month")
    notice_month = z3.Int("notice_month")
    late_fee = z3.Real("late_fee")
    rent_inc = z3.Real("rent_inc")

    c_a = notice_month >= 7                    # Must serve notice at Month 7 or later
    c_b = exit_month == notice_month + 3       # 3-month notice buffer pushes exit >= Month 10
    c_c = exit_month <= 9                      # Fixed-term exit blackout cutoff at Month 9
    distractor_d = z3.And(late_fee >= 0, late_fee <= 2000)
    distractor_e = z3.And(rent_inc >= 0, rent_inc <= 5)

    # Every 2-clause pair is individually SATISFIABLE -> pairwise heuristics miss the conflict!
    for pair in [(c_a, c_b), (c_a, c_c), (c_b, c_c)]:
        ps = z3.Solver()
        ps.add(*pair, distractor_d, distractor_e)
        assert ps.check() == z3.sat

    # Full 5-clause joint solve with core minimization isolates strictly {Clause_A, Clause_B, Clause_C}
    s2 = z3.Solver()
    s2.set(unsat_core=True)
    s2.set("core.minimize", True)
    s2.assert_and_track(c_a, "Clause_A")
    s2.assert_and_track(c_b, "Clause_B")
    s2.assert_and_track(c_c, "Clause_C")
    s2.assert_and_track(distractor_d, "Clause_D_Distractor")
    s2.assert_and_track(distractor_e, "Clause_E_Distractor")

    assert s2.check() == z3.unsat
    minimal_core = {str(x) for x in s2.unsat_core()}
    assert minimal_core == {"Clause_A", "Clause_B", "Clause_C"}


def test_verify_contract_wires_three_clause_minimal_unsat_core_end_to_end() -> None:
    """verify_contract() invokes extract_minimal_unsat_core and surfaces a 3-clause minimal core."""
    ir = TenancyContractIR(
        contract_title="3-Clause Symbolic Rent x Late Fee % x Cap",
        terms=[_base_term(rent=20000.0, duration=12, deposit_months=2.0)],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 4.1", 2, "Lock-in before Month 6."),
                rule_type="lock_in",
                applies_before_month=6,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=_ref("Clause 4.2", 2, "Break clause from Month 6 with 30 days notice."),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
            ),
        ],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause 9.1", 3, "Optional renewal capped at 10%; increase 5%."),
                auto_renew=False,
                rent_increase_percent=5.0,
                max_legal_or_agreed_increase_percent=10.0,
            )
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 7.1", 3, "Late fee is 1% of monthly rent per day after 5 grace days."),
                grace_period_days=5,
                daily_late_fee_percent=1.0,
            ),
            LatePaymentClause(
                ref=_ref("Addendum C", 5, "Total late fees shall never exceed HKD 2,000."),
                max_late_fee_cap=2000.0,
            ),
        ],
    )

    report = verify_contract(ir)
    assert report.status == "CRITICAL_CONFLICT"
    assert len(report.conflicts) == 1
    conflict = report.conflicts[0]
    assert conflict.conflict_type == "LATE_FEE_CAP_VIOLATION"
    assert len(conflict.unsat_core_labels) == 3
    assert {c.clause_id for c in conflict.involved_clauses} == {
        "Clause 1.1",
        "Clause 7.1",
        "Addendum C",
    }
    assert "joint_minimal_core=" in conflict.z3_formal_proof
    # Minimal core surfaced directly on VerificationReport excludes harmless distractors
    assert len(report.minimal_unsat_core_labels) == 3
    core_ids = {c.clause_id for c in report.minimal_unsat_core_clauses}
    assert core_ids == {"Clause 1.1", "Clause 7.1", "Addendum C"}
    assert "Clause 4.1" not in core_ids
    assert "Clause 4.2" not in core_ids
    assert "Clause 9.1" not in core_ids


def test_incomplete_template_suppresses_conflicts_and_routes_options_to_ambiguous() -> None:
    """Unfilled template returns INCOMPLETE_TEMPLATE, never CRITICAL_CONFLICT."""
    ir = TenancyContractIR(
        contract_title="Unfilled HK Tenancy Template",
        terms=[
            TermClause(
                ref=_ref("Schedule 1", 8, "Monthly rent HK$________"),
                monthly_rent=None,
                currency="HKD",
            )
        ],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 5a", 8, "Early termination allowed (* delete whichever is not applicable)."),
                rule_type="break_clause",
                applies_from_month=1,
                allow_termination=True,
                required_notice_days=30,
            ),
            ExitRuleClause(
                ref=_ref("Clause 5b", 8, "No early termination during first 12 months."),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            ),
        ],
        is_unfilled_template=True,
        template_indicators=["blank_currency_slot", "mutually_exclusive_option"],
    )

    report = verify_contract(ir)
    assert report.status == "INCOMPLETE_TEMPLATE"
    assert report.conflicts == []
    assert report.minimal_unsat_core_labels == []
    assert report.template_indicators == ["blank_currency_slot", "mutually_exclusive_option"]
    assert {c.clause_id for c in report.ambiguous_clauses} == {"Clause 5a", "Clause 5b"}


def test_statutory_clauses_zero_false_traps_and_currency_resolution() -> None:
    """Legitimate statutory clauses yield VERIFIED_CLEAN while real traps stay caught."""
    # Pattern matching UK statutory AST: annual base-rate interest + statutory periodic tenancy + GBP
    ir_stat = TenancyContractIR(
        contract_title="Statutory Model AST",
        terms=[
            TermClause(
                ref=_ref("Clause B4.1", 5, "begins on 02/02/2020 and ends on 02/02/2022"),
                lease_duration_months=24,
                monthly_rent=None,
                currency="HKD",  # Default noise on term without rent
            ),
            TermClause(
                ref=_ref("Clause B6.1", 6, "The rent is £ 230.77 per week, which is £ 1000.00 per month"),
                monthly_rent=1000.0,
                currency="GBP",
            ),
        ],
        exit_rules=[
            ExitRuleClause(
                ref=_ref("Clause 5(c)", 3, "If the Tenant fails to comply with clause 5(b), the Landlord may, by giving 15 days notice, terminate the tenancy."),
                rule_type="break_clause",
                allow_termination=True,
                required_notice_days=15,
            ),
            ExitRuleClause(
                ref=_ref("Clause 7(a)", 3, "If the Landlord fails to fulfil an obligation under clause 6, the Tenant may, by giving 30 days notice, terminate the tenancy."),
                rule_type="break_clause",
                allow_termination=True,
                required_notice_days=30,
            ),
        ],
        renewal_rules=[
            RenewalClause(
                ref=_ref("Clause B4.2", 5, "the Tenant shall occupy the Property under a statutory periodic tenancy in accordance with section 5(2) of the Housing Act 1988"),
                auto_renew=True,
                opt_out_notice_days=None,
                rent_increase_percent=None,
            )
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause B8.2", 7, "Interest of 3% above the Bank of England's base rate will be payable on any rent more than 14 days overdue."),
                grace_period_days=14,
                daily_late_fee_percent=3.0,
                max_late_fee_cap=None,
            )
        ],
    )
    report_stat = verify_contract(ir_stat)
    assert report_stat.status == "VERIFIED_CLEAN"
    assert report_stat.conflicts == []
    assert report_stat.worst_case_traps == []

    # Verify currency resolves to GBP from the rent-bearing term (not HKD default)
    from src.z3_engine import _extract_base_terms
    _, rent, _, currency = _extract_base_terms(ir_stat)
    assert rent == 1000.0
    assert currency == "GBP"

    # Real daily percentage trap (NOT annual base rate) MUST still be caught
    ir_real_trap = TenancyContractIR(
        contract_title="Commercial Uncapped Daily Pct Trap",
        terms=[_base_term(rent=20000.0, duration=12, deposit_months=2.0)],
        late_payment_rules=[
            LatePaymentClause(
                ref=_ref("Clause 8.1", 2, "Uncapped daily late fee of 1% of monthly rent per day after 3 grace days."),
                grace_period_days=3,
                daily_late_fee_percent=1.0,
                max_late_fee_cap=None,
            )
        ],
    )
    report_trap = verify_contract(ir_real_trap)
    assert report_trap.status == "FINANCIAL_TRAP_WARNING"
    assert len(report_trap.worst_case_traps) == 1
    assert report_trap.worst_case_traps[0].calculated_loss == 5400.0
