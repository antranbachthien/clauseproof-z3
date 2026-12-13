"""Reproducible 10-contract English residential tenancy benchmark suite (30 What-If queries)."""

from __future__ import annotations

from typing import List, Literal
from pydantic import BaseModel, Field


class WhatIfQuery(BaseModel):
    """A single What-If scenario with exact hand-verified legal and financial ground truth."""

    scenario_id: int
    exit_month: int
    notice_days: int
    late_days: int
    expected_can_terminate_legally: bool
    expected_total_financial_loss: float


class BenchmarkContract(BaseModel):
    """A multi-page residential tenancy contract with ground-truth labels and PII list."""

    contract_id: str
    title: str
    category: Literal["conflict", "trap", "clean"]
    raw_text: str
    pii_ground_truth: List[str] = Field(default_factory=list)
    expected_status: Literal["CRITICAL_CONFLICT", "FINANCIAL_TRAP_WARNING", "VERIFIED_CLEAN"]
    expected_conflict_types: List[str] = Field(default_factory=list)
    expected_worst_case_exposure: float
    what_if_queries: List[WhatIfQuery] = Field(default_factory=list)


BENCHMARK_CONTRACTS: List[BenchmarkContract] = [
    # -------------------------------------------------------------------------
    # C01: Conflict — Lock-in vs Break + Deposit Refund vs Forfeiture + Notice Period
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C01_conflict_break_deposit_notice",
        title="Conflict 1: Break Clause vs. Lock-In, Deposit Forfeiture & Notice Period",
        category="conflict",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C01 - HARBOUR VIEW)
Date of Agreement: 15 August 2026

PARTIES AND PREMISES
Landlord: Mr. David Wing-Kit Chan
HKID No.: A123456(7)
Phone: +852 9123 4567
Email: david.chan@hkproperty.example.com
Bank: HSBC Hong Kong
Bank Account No.: 004-812-345678-001

Tenant: Ms. Emily Siu-Ling Wong
HKID No.: C654321(A)
Phone: +852 9876 5432
Email: emily.wong@student.example.hk

Premises: Flat 12B, 12/F, Harbour View Tower, 88 Connaught Road West, Sai Ying Pun

CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT
The Landlord lets and the Tenant takes the Premises for a fixed
term of 12 months commencing on 1 September 2026 and ending on
31 August 2027. The monthly rent shall be HKD 18,000 per month,
payable in advance on the 1st day of each calendar month.
Upon signing this Agreement, the Tenant shall pay a security
deposit equal to 2 months rent (HKD 36,000) to be held by the
Landlord against breach of any covenant herein.

CLAUSE 2.1 - PAYMENT METHOD
All monthly rent payments shall be transferred to the Landlord's
designated bank account stated above on or before the due date.

CLAUSE 3.1 - UTILITIES AND MANAGEMENT FEES
The Tenant shall pay all charges for electricity, water, gas, and
telecommunications consumed at the Premises during the tenancy.

--- PAGE 2 ---
CLAUSE 4.1 - STRICT LOCK-IN PERIOD
The first twelve (12) months of this tenancy constitute a strict
lock-in period. Early termination by the Tenant before Month 12
is strictly prohibited under any circumstances, and the Tenant
shall remain liable for the full term.

CLAUSE 4.2 - TENANT BREAK CLAUSE
Notwithstanding Clause 4.1, the Tenant shall be entitled to
terminate this tenancy early starting from Month 6 onwards by
serving 30 days prior written notice to the Landlord and paying
an early termination penalty equal to 1 month rent (HKD 18,000).
Upon satisfaction of these conditions and vacant handover of the
Premises, the Landlord shall refund 100% of the security deposit
in full within 14 days.

CLAUSE 5.1 - QUIET ENJOYMENT AND USE
The Premises shall be used solely for private residential
occupation by the Tenant. Subletting or assigning the Premises
without prior written consent of the Landlord is prohibited.

--- PAGE 3 ---
ADDENDUM A - SPECIAL EARLY TERMINATION & DEPOSIT FORFEITURE
Notwithstanding any other provision in this Agreement, if the
Tenant terminates the tenancy before Month 12 for any reason,
the Tenant shall automatically forfeit 100% of the security
deposit (HKD 36,000) AND must provide at least 60 days prior
written notice before the intended vacating date.

CLAUSE 6.1 - GOVERNING LAW
This Agreement shall be governed by and construed in accordance
with the laws of the Hong Kong Special Administrative Region.

Signed by Landlord: Mr. David Wing-Kit Chan
Signed by Tenant: Ms. Emily Siu-Ling Wong""",
        pii_ground_truth=[
            "David Wing-Kit Chan",
            "A123456(7)",
            "+852 9123 4567",
            "david.chan@hkproperty.example.com",
            "004-812-345678-001",
            "Emily Siu-Ling Wong",
            "C654321(A)",
            "+852 9876 5432",
            "emily.wong@student.example.hk",
            "Flat 12B, 12/F, Harbour View Tower, 88 Connaught Road West, Sai Ying Pun",
        ],
        expected_status="CRITICAL_CONFLICT",
        expected_conflict_types=[
            "LOCK_IN_VS_BREAK_CLAUSE",
            "DEPOSIT_REFUND_VS_FORFEITURE",
            "NOTICE_PERIOD_CONFLICT",
        ],
        expected_worst_case_exposure=54000.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=6,
                notice_days=30,
                late_days=0,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=54000.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=3,
                notice_days=60,
                late_days=0,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=36000.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=12,
                notice_days=30,
                late_days=0,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=0.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C02: Conflict — Rent Escalation Cap Violation + Late Fee Cap Violation (4 pages)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C02_conflict_rent_cap_and_late_cap",
        title="Conflict 2: Renewal Rent Cap Violation & Cross-Page Late Fee Cap Conflict",
        category="conflict",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C02 - KOWLOON STATION RESIDENCE)
Date of Agreement: 10 September 2026

PARTIES AND PREMISES
Landlord: Mr. Terence Man-Ho Cheung
HKID No.: B482910(3)
Phone: +852 9411 2208
Email: terence.cheung@klnestates.example.com
Bank: Standard Chartered Bank (Hong Kong)
Bank Account No.: 447-109-882341-002

Tenant: Ms. Natalie Sum-Yee Ng
HKID No.: D719304(5)
Phone: +852 6308 7741
Email: natalie.ng@polyu.example.hk

Premises: Flat 24C, 24/F, Cullinan Towers, 1 Austin Road West, Tsim Sha Tsui

SECTION 2.1 - LEASE TERM, RENT, AND DEPOSIT
The Landlord lets the Premises for a fixed term of 24 months
commencing on 1 October 2026 and expiring on 30 September 2028.
The monthly rent shall be HKD 25,000 per month, payable on the
1st day of each calendar month. Upon signing, the Tenant shall
pay a security deposit equal to 2 months rent (HKD 50,000).

--- PAGE 2 ---
SECTION 5.1 - INITIAL LOCK-IN PERIOD
Early termination by the Tenant is prohibited during the first
eleven months (before Month 12) of this tenancy.

SECTION 5.2 - BREAK CLAUSE FROM MONTH 12
From Month 12 onwards, the Tenant may terminate this tenancy
early without any early exit penalty (0 months rent penalty) by
giving 30 days prior written notice. Upon vacant handover, the
Landlord shall refund 100% of the security deposit in full.

SECTION 6.1 - REPAIRS AND FIXTURES
The Landlord shall maintain structural walls, main plumbing, and
waterproofing, while the Tenant keeps interior fixtures clean.

--- PAGE 3 ---
SECTION 8.1 - AGREED RENT ESCALATION CAP
In accordance with the Landlord's housing co-op covenant, the
maximum agreed rent increase upon any renewal of this tenancy
shall not exceed 8% above the prevailing monthly rent.

SECTION 8.2 - AUTOMATIC RENEWAL AND RENT ESCALATION
Unless the Tenant delivers at least 60 days prior written
opt-out notice before the expiry of the 24-month term, this
tenancy shall automatically renew for a further 12 months with
an automatic 15% monthly rent increase (to HKD 28,750 per month).

SECTION 9.1 - DAILY LATE PAYMENT CHARGE
If monthly rent remains unpaid after a 2 days grace period from
the due date, the Tenant shall pay an uncapped daily late fee of
HKD 350 per day for every overdue day until settled in full,
with no maximum cap under this Section.

--- PAGE 4 ---
SCHEDULE B - CLAUSE B.2 - LATE PAYMENT FEE CAP
Notwithstanding Section 9.1, the total late payment charges
accrued in any single overdue calendar month shall be strictly
capped at a maximum of HKD 3,000.

SECTION 10.1 - GOVERNING LAW
This Agreement is governed by the laws of Hong Kong SAR.

Signed by Landlord: Mr. Terence Man-Ho Cheung
Signed by Tenant: Ms. Natalie Sum-Yee Ng""",
        pii_ground_truth=[
            "Terence Man-Ho Cheung",
            "B482910(3)",
            "+852 9411 2208",
            "terence.cheung@klnestates.example.com",
            "447-109-882341-002",
            "Natalie Sum-Yee Ng",
            "D719304(5)",
            "+852 6308 7741",
            "natalie.ng@polyu.example.hk",
            "Flat 24C, 24/F, Cullinan Towers, 1 Austin Road West, Tsim Sha Tsui",
        ],
        expected_status="CRITICAL_CONFLICT",
        expected_conflict_types=[
            "RENT_ESCALATION_CAP_VIOLATION",
            "LATE_FEE_CAP_VIOLATION",
        ],
        expected_worst_case_exposure=9800.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=6,
                notice_days=30,
                late_days=12,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=3500.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=15,
                notice_days=30,
                late_days=2,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=0.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=15,
                notice_days=15,
                late_days=22,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=7000.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C03: Conflict — Lock-in vs Break + Notice Period Conflict (Appendix 90d vs 30d)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C03_conflict_notice_and_lockin",
        title="Conflict 3: Lock-In Period vs. Break Clause & 30-Day vs. 90-Day Notice Conflict",
        category="conflict",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C03 - QUARRY BAY GARDEN)
Date of Agreement: 22 September 2026

PARTIES AND PREMISES
Landlord: Mrs. Vivian Pui-Shan Ho
HKID No.: E593218(4)
Phone: +852 9204 5519
Email: vivian.ho@easternproperties.example.com
Bank: Bank of East Asia
Bank Account No.: 015-514-609123-004

Tenant: Mr. Gabriel Chun-Kit Lau
HKID No.: G842109(6)
Phone: +852 5672 3390
Email: gabriel.lau@hkust.example.hk

Premises: Flat 9D, 9/F, Taikoo Place Court, 28 King's Road, Quarry Bay

ARTICLE 1.1 - TERM, MONTHLY RENT, AND DEPOSIT
The Landlord lets the Premises for a fixed term of 18 months
commencing on 1 October 2026 and ending on 31 March 2028.
Monthly rent is HKD 22,000 per month, payable on the 1st day of
each month. Upon signing, the Tenant shall deposit 2 months rent
(HKD 44,000) as security deposit.

ARTICLE 2.1 - UTILITIES AND MANAGEMENT
The Tenant shall settle metered electricity, water, and internet
charges directly with utility providers.

--- PAGE 2 ---
ARTICLE 4.1 - STRICT TENANCY LOCK-IN
The first nine (9) months of this Agreement are a strict lock-in
period. Early termination by the Tenant before Month 10 is
strictly prohibited under all circumstances.

ARTICLE 4.2 - EARLY BREAK CLAUSE
Notwithstanding Article 4.1, the Tenant may terminate this tenancy
early from Month 7 onwards by giving 30 days prior written notice
and paying an early termination penalty equal to 1.5 months rent
(HKD 33,000).

ARTICLE 5.1 - PEACEFUL ENJOYMENT
The Landlord covenants that the Tenant paying rent and observing
all terms shall peaceably hold the Premises without interruption.

--- PAGE 3 ---
APPENDIX 1 - CLAUSE A.1 - MANDATORY EXTENDED NOTICE
Notwithstanding Article 4.2, any early termination notice served
by the Tenant before Month 18 shall require at least 90 days
prior written notice before the intended vacating date.

ARTICLE 7.1 - CAPPED PERCENTAGE LATE FEE
Rent enjoys a 5 days grace period after the monthly due date.
If rent remains unpaid after the grace period, a daily late fee
of 0.5% of monthly rent per day (HKD 110 per day) shall apply,
strictly capped at a maximum of HKD 1,500 per overdue month.

ARTICLE 8.1 - GOVERNING LAW
This Agreement shall be governed by the laws of Hong Kong SAR.

Signed by Landlord: Mrs. Vivian Pui-Shan Ho
Signed by Tenant: Mr. Gabriel Chun-Kit Lau""",
        pii_ground_truth=[
            "Vivian Pui-Shan Ho",
            "E593218(4)",
            "+852 9204 5519",
            "vivian.ho@easternproperties.example.com",
            "015-514-609123-004",
            "Gabriel Chun-Kit Lau",
            "G842109(6)",
            "+852 5672 3390",
            "gabriel.lau@hkust.example.hk",
            "Flat 9D, 9/F, Taikoo Place Court, 28 King's Road, Quarry Bay",
        ],
        expected_status="CRITICAL_CONFLICT",
        expected_conflict_types=[
            "LOCK_IN_VS_BREAK_CLAUSE",
            "NOTICE_PERIOD_CONFLICT",
        ],
        expected_worst_case_exposure=34500.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=8,
                notice_days=30,
                late_days=10,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=33550.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=12,
                notice_days=90,
                late_days=25,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=34500.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=12,
                notice_days=45,
                late_days=3,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=33000.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C04: Conflict — Quadruple Cross-Page Conflict (Lock-in, Deposit, Rent Cap, Late Cap)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C04_conflict_quadruple_crosspage",
        title="Conflict 4: Four-Way Cross-Page Conflict (Lock-In, Deposit, Rent Cap & Late Fee Cap)",
        category="conflict",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C04 - MID-LEVELS TERRACE)
Date of Agreement: 01 October 2026

PARTIES AND PREMISES
Landlord: Dr. Raymond Chi-Wai Tang
HKID No.: H310492(1)
Phone: +852 9812 4401
Email: raymond.tang@centralholdings.example.com
Bank: HSBC Hong Kong
Bank Account No.: 004-771-903412-008

Tenant: Ms. Chloe Wing-Yan Lam
HKID No.: K905128(2)
Phone: +852 6129 8854
Email: chloe.lam@hkbu.example.hk

Premises: Flat 18A, 18/F, Dynasty Court, 23 Old Peak Road, Mid-Levels

CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT
The Landlord lets the Premises for a fixed term of 12 months
commencing on 1 November 2026 and ending on 31 October 2027.
Monthly rent is HKD 30,000 per month, payable on the 1st day of
each calendar month. Upon signing, the Tenant shall pay a security
deposit equal to 2 months rent (HKD 60,000).

--- PAGE 2 ---
CLAUSE 3.1 - STRICT LOCK-IN PERIOD
The Tenant is bound by a strict lock-in period during the first
eight months. Early termination by the Tenant before Month 9 is
strictly prohibited.

CLAUSE 3.2 - TENANT BREAK CLAUSE
Notwithstanding Clause 3.1, the Tenant may terminate this tenancy
early from Month 5 onwards by giving 30 days prior written notice
and paying an early exit penalty of 0.5 months rent (HKD 15,000).
Upon meeting these terms and vacant handover, the Landlord shall
refund 100% of the security deposit in full.

--- PAGE 3 ---
CLAUSE 6.1 - MAXIMUM RENEWAL RENT CAP
The Landlord and Tenant expressly agree that the maximum annual
rent increase upon any lease renewal shall be capped at 5%.

CLAUSE 6.2 - AUTOMATIC RENEWAL ESCALATION
Unless the Tenant serves 60 days prior written opt-out notice
before expiry, this tenancy shall automatically renew for 12
months with an automatic 10% rent increase (to HKD 33,000 per month).

CLAUSE 7.1 - ZERO-GRACE UNCAPPED LATE FEE
With a 0 days grace period after the due date, the Tenant shall
pay an uncapped daily late fee of HKD 500 per overdue day until
settled in full, with no maximum cap under this Clause.

--- PAGE 4 ---
ADDENDUM C - CLAUSE C.1 - PARTIAL DEPOSIT FORFEITURE
If the Tenant terminates the tenancy before Month 9 for any
reason, the Tenant shall automatically forfeit 50% of the security
deposit (HKD 30,000).

ADDENDUM C - CLAUSE C.2 - LATE FEE CEILING
Notwithstanding Clause 7.1, total late payment fees charged in
any overdue month shall not exceed a maximum cap of HKD 4,000.

Signed by Landlord: Dr. Raymond Chi-Wai Tang
Signed by Tenant: Ms. Chloe Wing-Yan Lam""",
        pii_ground_truth=[
            "Raymond Chi-Wai Tang",
            "H310492(1)",
            "+852 9812 4401",
            "raymond.tang@centralholdings.example.com",
            "004-771-903412-008",
            "Chloe Wing-Yan Lam",
            "K905128(2)",
            "+852 6129 8854",
            "chloe.lam@hkbu.example.hk",
            "Flat 18A, 18/F, Dynasty Court, 23 Old Peak Road, Mid-Levels",
        ],
        expected_status="CRITICAL_CONFLICT",
        expected_conflict_types=[
            "LOCK_IN_VS_BREAK_CLAUSE",
            "DEPOSIT_REFUND_VS_FORFEITURE",
            "RENT_ESCALATION_CAP_VIOLATION",
            "LATE_FEE_CAP_VIOLATION",
        ],
        expected_worst_case_exposure=60000.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=6,
                notice_days=30,
                late_days=10,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=50000.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=10,
                notice_days=30,
                late_days=4,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=17000.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=3,
                notice_days=30,
                late_days=0,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=30000.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C05: Trap — Auto-Renewal 12% + Uncapped HKD 400/day Late Fee + Discretionary Deduction
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C05_trap_autorenewal_uncapped_discretionary",
        title="Trap 1: Hidden Auto-Renewal Hike, Uncapped Late Fee & Discretionary Deductions",
        category="trap",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C05 - FESTIVAL COURT)
Date of Agreement: 20 August 2026

PARTIES AND PREMISES
Landlord: Mr. Kenneth Ho-Yin Leung
HKID No.: B234567(8)
Phone: +852 6234 5678
Email: kenneth.leung@kowloonhomes.example.com
Bank: Bank of China (Hong Kong)
Bank Account No.: 012-875-203948-002

Tenant: Ms. Rachel Ka-Yan Lam
HKID No.: D765432(1)
Phone: +852 6789 4321
Email: rachel.lam@cityu.example.hk

Premises: Flat 8A, 8/F, Festival Court, 22 Tat Chee Avenue, Kowloon Tong

CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT
The Landlord lets the Premises for a fixed term of 12 months
starting on 1 September 2026 at a monthly rent of HKD 20,000
per month. The Tenant shall pay a security deposit of 2 months
rent (HKD 40,000) upon signing this Agreement.

CLAUSE 2.1 - PAYMENT AND RECEIPTS
Monthly rent is payable on the 1st day of each month via bank
transfer to the Landlord's designated bank account listed above.

--- PAGE 2 ---
CLAUSE 4.1 - FIXED TERM LOCK-IN
This tenancy is granted for a fixed term of 12 months. Early
termination by the Tenant before Month 12 is not permitted.

CLAUSE 7.1 - AUTOMATIC RENEWAL AND RENT ESCALATION
Unless the Tenant delivers at least 90 days prior written
opt-out notice before expiry of the term, this tenancy shall
automatically renew for a further 12 months with an automatic
12% monthly rent increase (to HKD 22,400 per month).

CLAUSE 8.2 - UNCAPPED LATE PAYMENT FEE
If rent remains unpaid after a 3 days grace period from the due
date, the Tenant shall pay an uncapped daily late fee of
HKD 400 per day for every overdue day until settled in full,
with no maximum cap on total accrued late fees.

--- PAGE 3 ---
CLAUSE 9.1 - ROUTINE MAINTENANCE
The Tenant shall keep the interior of the Premises, fixtures,
and electrical appliances in clean and tenantable condition,
fair wear and tear excepted.

CLAUSE 10.4 - DISCRETIONARY DEDUCTIONS
Landlord may deduct reasonable administrative and refurbishment
charges at Landlord's sole discretion from the security deposit
upon termination or expiry of the tenancy.

Signed by Landlord: Mr. Kenneth Ho-Yin Leung
Signed by Tenant: Ms. Rachel Ka-Yan Lam""",
        pii_ground_truth=[
            "Kenneth Ho-Yin Leung",
            "B234567(8)",
            "+852 6234 5678",
            "kenneth.leung@kowloonhomes.example.com",
            "012-875-203948-002",
            "Rachel Ka-Yan Lam",
            "D765432(1)",
            "+852 6789 4321",
            "rachel.lam@cityu.example.hk",
            "Flat 8A, 8/F, Festival Court, 22 Tat Chee Avenue, Kowloon Tong",
        ],
        expected_status="FINANCIAL_TRAP_WARNING",
        expected_conflict_types=[],
        expected_worst_case_exposure=10800.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=5,
                notice_days=30,
                late_days=15,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=4800.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=12,
                notice_days=90,
                late_days=3,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=0.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=10,
                notice_days=60,
                late_days=30,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=10800.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C06: Trap — Double Financial Blow (2m Penalty + 100% Deposit Forfeiture) + Uncapped 1% Late Fee
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C06_trap_heavy_penalty_forfeiture_pct_late",
        title="Trap 2: Double Exit Penalty + Full Deposit Forfeiture & Uncapped 1% Daily Late Fee",
        category="trap",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C06 - SHATIN PLAZA)
Date of Agreement: 05 October 2026

PARTIES AND PREMISES
Landlord: Mr. Vincent Kwok-Keung Tam
HKID No.: C192837(4)
Phone: +852 9335 1280
Email: vincent.tam@ntproperties.example.com
Bank: Hang Seng Bank
Bank Account No.: 024-390-551204-001

Tenant: Mr. Daniel Yat-Long Hui
HKID No.: M401928(3)
Phone: +852 6884 2109
Email: daniel.hui@cuhk.example.hk

Premises: Flat 6B, 6/F, New Town Plaza Tower, 18 Sha Tin Centre Street, Sha Tin

SECTION 1.1 - TERM, RENT, AND DEPOSIT
The Landlord lets the Premises for a fixed term of 12 months
commencing on 1 November 2026 at a monthly rent of HKD 15,000 per
month. Upon signing, the Tenant shall pay a security deposit of
2 months rent (HKD 30,000).

--- PAGE 2 ---
SECTION 4.1 - INITIAL LOCK-IN PERIOD
Early termination by the Tenant is strictly prohibited during the
first three months (before Month 4) of the tenancy.

SECTION 4.2 - EARLY EXIT WITH HEAVY PENALTY AND FORFEITURE
From Month 4 onwards (before Month 12), the Tenant may terminate
this tenancy early by serving 30 days prior written notice,
paying an early termination penalty equal to 2 months rent
(HKD 30,000), AND forfeiting 100% of the security deposit
(HKD 30,000), as the security deposit is strictly non-refundable
upon early termination.

--- PAGE 3 ---
SECTION 6.1 - UNCAPPED PERCENTAGE LATE PAYMENT FEE
If rent remains unpaid after a 2 days grace period from the due
date, the Tenant shall pay an uncapped daily late fee equal to
1% of the monthly rent per day (HKD 150 per day) for every
overdue day until paid in full, with no maximum cap.

SECTION 7.1 - CLEAN HANDOVER
At the natural expiry of Month 12, the Landlord shall inspect the
Premises and return any undisputed deposit balance within 14 days.

Signed by Landlord: Mr. Vincent Kwok-Keung Tam
Signed by Tenant: Mr. Daniel Yat-Long Hui""",
        pii_ground_truth=[
            "Vincent Kwok-Keung Tam",
            "C192837(4)",
            "+852 9335 1280",
            "vincent.tam@ntproperties.example.com",
            "024-390-551204-001",
            "Daniel Yat-Long Hui",
            "M401928(3)",
            "+852 6884 2109",
            "daniel.hui@cuhk.example.hk",
            "Flat 6B, 6/F, New Town Plaza Tower, 18 Sha Tin Centre Street, Sha Tin",
        ],
        expected_status="FINANCIAL_TRAP_WARNING",
        expected_conflict_types=[],
        expected_worst_case_exposure=64200.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=6,
                notice_days=30,
                late_days=12,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=61500.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=8,
                notice_days=15,
                late_days=0,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=60000.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=12,
                notice_days=30,
                late_days=22,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=3000.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C07: Trap — Discretionary Deposit Deduction + Silent Auto-Renewal (75d opt-out, 8% hike)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C07_trap_discretionary_and_silent_autorenewal",
        title="Trap 3: Sole-Discretion Deductions & 75-Day Opt-Out Auto-Renewal Trap",
        category="trap",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C07 - LOHAS PARK RESIDENCE)
Date of Agreement: 12 October 2026

PARTIES AND PREMISES
Landlord: Ms. Catherine Wing-Sze Chow
HKID No.: E739104(2)
Phone: +852 9552 8014
Email: catherine.chow@tkorealty.example.com
Bank: Citibank Hong Kong
Bank Account No.: 006-391-840219-005

Tenant: Mr. Marcus Tsz-Him Fok
HKID No.: P518293(0)
Phone: +852 5291 4082
Email: marcus.fok@eduhk.example.hk

Premises: Flat 31E, 31/F, Malibu Tower, 1 Lohas Park Road, Tseung Kwan O

ARTICLE 1.1 - TERM, RENT, AND DEPOSIT
The Landlord lets the Premises for a fixed term of 12 months
commencing on 1 November 2026 at a monthly rent of HKD 24,000
per month. Upon signing, the Tenant shall pay a security deposit
of 2 months rent (HKD 48,000).

--- PAGE 2 ---
ARTICLE 3.1 - FIXED TERM LOCK-IN
This tenancy is granted for a fixed term of 12 months. Early
termination by the Tenant before Month 12 is not permitted.

ARTICLE 5.1 - AUTOMATIC RENEWAL WITH 8% ESCALATION
Unless the Tenant serves at least 75 days prior written opt-out
notice before expiry of the 12-month term, this tenancy shall
automatically renew for a further 12 months with an automatic
8% monthly rent increase (to HKD 25,920 per month).

ARTICLE 6.1 - CAPPED LATE PAYMENT FEE
Rent is subject to a 5 days grace period from the due date. If
unpaid thereafter, a daily late fee of HKD 200 per day shall
apply, strictly capped at HKD 2,000 per overdue month.

--- PAGE 3 ---
ARTICLE 8.3 - SOLE-DISCRETION DEPOSIT DEDUCTIONS
Upon vacating the Premises, the Landlord may deduct unspecified
restoration, inspection, cleaning, and management charges from
the security deposit at the Landlord's sole and absolute
discretion without prior itemised receipts.

Signed by Landlord: Ms. Catherine Wing-Sze Chow
Signed by Tenant: Mr. Marcus Tsz-Him Fok""",
        pii_ground_truth=[
            "Catherine Wing-Sze Chow",
            "E739104(2)",
            "+852 9552 8014",
            "catherine.chow@tkorealty.example.com",
            "006-391-840219-005",
            "Marcus Tsz-Him Fok",
            "P518293(0)",
            "+852 5291 4082",
            "marcus.fok@eduhk.example.hk",
            "Flat 31E, 31/F, Malibu Tower, 1 Lohas Park Road, Tseung Kwan O",
        ],
        expected_status="FINANCIAL_TRAP_WARNING",
        expected_conflict_types=[],
        expected_worst_case_exposure=2000.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=7,
                notice_days=30,
                late_days=10,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=1000.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=12,
                notice_days=90,
                late_days=20,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=2000.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=12,
                notice_days=75,
                late_days=4,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=0.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C08: Clean — Standard HK Lease (Sample 3 archetype)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C08_clean_standard_hk_lease",
        title="Clean 1: Fair Standard HK Tenancy (Self-Capped Late Fee & Non-Overlapping Break)",
        category="clean",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C08 - MID-LEVELS GARDEN)
Date of Agreement: 25 August 2026

PARTIES AND PREMISES
Landlord: Mrs. Grace Mei-Ling Cheung
HKID No.: E345678(9)
Phone: +852 5111 2233
Email: grace.cheung@islandflats.example.com
Bank: Hang Seng Bank
Bank Account No.: 024-510-998877-003

Tenant: Mr. Jason Tsz-Hin Kwok
HKID No.: G876543(2)
Phone: +852 5444 6677
Email: jason.kwok@hku.example.hk

Premises: Flat 5C, 5/F, Mid-Levels Garden, 15 Caine Road, Central

CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT
The Landlord lets the Premises for a fixed term of 12 months
commencing 1 September 2026 at a monthly rent of HKD 16,000 per
month. Upon signing, the Tenant shall place a security deposit
of 2 months rent (HKD 32,000) refundable at the end of tenancy.

CLAUSE 2.1 - UTILITIES
The Tenant shall settle all metered water, electricity, and gas
charges incurred during occupation.

--- PAGE 2 ---
CLAUSE 4.1 - INITIAL LOCK-IN PERIOD
Early termination by the Tenant is prohibited during the initial
five months (before Month 6) of the tenancy term.

CLAUSE 4.2 - MUTUAL BREAK CLAUSE
From Month 6 onwards, the Tenant may terminate this tenancy early
by giving 30 days prior written notice and paying an early exit
fee of 1 month rent (HKD 16,000). Upon vacant handover, the
Landlord shall refund 100% of the security deposit in full.

CLAUSE 6.1 - OPTIONAL RENEWAL TERMS
There is no automatic renewal of this tenancy (auto_renew is
disabled). Any extension requires mutual written consent at least
30 days prior to expiry, with any proposed rent increase fixed
at 5% and subject to an agreed maximum cap of 10%.

--- PAGE 3 ---
CLAUSE 7.1 - CAPPED LATE PAYMENT FEE
Rent enjoys a 5 days grace period after the monthly due date.
If rent remains unpaid thereafter, a daily late fee of HKD 150
per day shall apply, strictly capped at a maximum of HKD 2,000
per overdue month.

CLAUSE 8.1 - TRANSPARENT HANDOVER
Upon termination, the Tenant shall return all keys and settle
verified metered utility bills. No arbitrary or discretionary
deductions may be made from the security deposit.

Signed by Landlord: Mrs. Grace Mei-Ling Cheung
Signed by Tenant: Mr. Jason Tsz-Hin Kwok""",
        pii_ground_truth=[
            "Grace Mei-Ling Cheung",
            "E345678(9)",
            "+852 5111 2233",
            "grace.cheung@islandflats.example.com",
            "024-510-998877-003",
            "Jason Tsz-Hin Kwok",
            "G876543(2)",
            "+852 5444 6677",
            "jason.kwok@hku.example.hk",
            "Flat 5C, 5/F, Mid-Levels Garden, 15 Caine Road, Central",
        ],
        expected_status="VERIFIED_CLEAN",
        expected_conflict_types=[],
        expected_worst_case_exposure=18000.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=4,
                notice_days=30,
                late_days=0,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=0.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=8,
                notice_days=30,
                late_days=15,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=17500.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=12,
                notice_days=30,
                late_days=25,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=2000.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C09: Clean — 24-Month Exact Boundary Lease (Hard FPR Test)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C09_clean_24m_exact_boundary_lease",
        title="Clean 2: 24-Month Exact Boundary Lease (Self-Capped % Late Fee & 11+13 Break)",
        category="clean",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C09 - OLYMPIC CITY COURT)
Date of Agreement: 18 October 2026

PARTIES AND PREMISES
Landlord: Mr. Desmond Kai-Ming Yeung
HKID No.: F204819(7)
Phone: +852 9771 3045
Email: desmond.yeung@westklnflats.example.com
Bank: DBS Bank (Hong Kong)
Bank Account No.: 016-478-112930-007

Tenant: Ms. Phoebe Hiu-Tung Tsang
HKID No.: R629401(8)
Phone: +852 6450 9912
Email: phoebe.tsang@ln.example.hk

Premises: Flat 19F, 19/F, Imperial Cullinan, 10 Hoi Fai Road, Tai Kok Tsui

SECTION 1.1 - TERM, RENT, AND DEPOSIT
The Landlord lets the Premises for a fixed term of 24 months
commencing on 1 November 2026 at a monthly rent of HKD 22,000
per month. Upon signing, the Tenant shall place a security deposit
of 2 months rent (HKD 44,000), refundable upon compliant handover.

--- PAGE 2 ---
SECTION 4.1 - INITIAL LOCK-IN PERIOD
Early termination by the Tenant is prohibited during the initial
eleven months (before Month 12) of the tenancy term.

SECTION 4.2 - BREAK CLAUSE FROM MONTH 12
From Month 12 onwards, the Tenant may terminate this tenancy early
by serving 60 days prior written notice and paying a reduced early
exit fee of 0.5 months rent (HKD 11,000). Upon vacant handover,
the Landlord shall refund 100% of the security deposit in full.

SECTION 5.1 - OPTIONAL EXTENSION WITHOUT AUTO-RENEWAL
This Agreement has no automatic renewal (auto_renew is false).
Any renewal requires mutual written consent 30 days prior to
expiry, with a fixed 4% rent adjustment within an agreed maximum
cap of 6%.

--- PAGE 3 ---
SECTION 6.1 - SELF-CAPPED PERCENTAGE LATE FEE
Rent enjoys a 3 days grace period after the monthly due date.
If rent remains unpaid thereafter, a daily late fee of 0.5% of
monthly rent per day (HKD 110 per day) shall apply, strictly
capped at a maximum of HKD 1,000 per overdue month.

SECTION 7.1 - TRANSPARENT DEPOSIT RETURN
Upon handover, the Tenant shall return all keys and pay verified
utility bills. No arbitrary or discretionary deductions may be
taken from the security deposit.

Signed by Landlord: Mr. Desmond Kai-Ming Yeung
Signed by Tenant: Ms. Phoebe Hiu-Tung Tsang""",
        pii_ground_truth=[
            "Desmond Kai-Ming Yeung",
            "F204819(7)",
            "+852 9771 3045",
            "desmond.yeung@westklnflats.example.com",
            "016-478-112930-007",
            "Phoebe Hiu-Tung Tsang",
            "R629401(8)",
            "+852 6450 9912",
            "phoebe.tsang@ln.example.hk",
            "Flat 19F, 19/F, Imperial Cullinan, 10 Hoi Fai Road, Tai Kok Tsui",
        ],
        expected_status="VERIFIED_CLEAN",
        expected_conflict_types=[],
        expected_worst_case_exposure=12000.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=11,
                notice_days=60,
                late_days=0,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=0.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=12,
                notice_days=60,
                late_days=10,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=11770.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=18,
                notice_days=30,
                late_days=20,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=12000.0,
            ),
        ],
    ),

    # -------------------------------------------------------------------------
    # C10: Clean — Flexible Student Studio (Zero Exit Fee Break + 7d Grace Capped Late Fee)
    # -------------------------------------------------------------------------
    BenchmarkContract(
        contract_id="C10_clean_flexible_student_studio",
        title="Clean 3: Flexible Student Studio (0-Penalty Break from Month 4 & Capped Late Fee)",
        category="clean",
        raw_text="""--- PAGE 1 ---
RESIDENTIAL TENANCY AGREEMENT (C10 - KENNEDY TOWN STUDIO)
Date of Agreement: 24 October 2026

PARTIES AND PREMISES
Landlord: Mrs. Angela Wai-Yin Lo
HKID No.: A890123(5)
Phone: +852 9108 6623
Email: angela.lo@westislandstudios.example.com
Bank: HSBC Hong Kong
Bank Account No.: 004-215-774890-009

Tenant: Mr. Ivan Lok-Yin Poon
HKID No.: Y314159(2)
Phone: +852 6902 1148
Email: ivan.poon@hku.example.hk

Premises: Flat 4D, 4/F, Belcher Court, 55 Belcher's Street, Kennedy Town

CLAUSE 1.1 - TERM, RENT, AND DEPOSIT
The Landlord lets the studio Premises for a fixed term of 12
months commencing on 1 November 2026 at a monthly rent of
HKD 12,000 per month. Upon signing, the Tenant shall place a
security deposit equal to 1 month rent (HKD 12,000).

--- PAGE 2 ---
CLAUSE 3.1 - SHORT INITIAL LOCK-IN
Early termination by the Tenant is prohibited during the initial
three months (before Month 4) of the tenancy term.

CLAUSE 3.2 - FLEXIBLE STUDENT BREAK CLAUSE
From Month 4 onwards, the Tenant may terminate this tenancy early
by giving 30 days prior written notice with zero early exit
penalty (HKD 0 penalty). Upon vacant handover, the Landlord shall
refund 100% of the security deposit in full.

CLAUSE 5.1 - NO AUTOMATIC RENEWAL
There is no automatic renewal of this tenancy (auto_renew is
disabled). Any extension requires mutual written agreement 30
days before expiry, with a 3% rent adjustment subject to an
agreed maximum cap of 5%.

--- PAGE 3 ---
CLAUSE 6.1 - CAPPED LATE PAYMENT FEE
Rent enjoys a 7 days grace period after the monthly due date.
If rent remains unpaid thereafter, a daily late fee of HKD 100
per day shall apply, strictly capped at a maximum of HKD 1,000
per overdue month.

CLAUSE 7.1 - FULL DEPOSIT REFUND GUARANTEE
Within 14 days of vacant handover, the Landlord shall return the
entire security deposit in full; zero discretionary or arbitrary
deductions are permitted.

Signed by Landlord: Mrs. Angela Wai-Yin Lo
Signed by Tenant: Mr. Ivan Lok-Yin Poon""",
        pii_ground_truth=[
            "Angela Wai-Yin Lo",
            "A890123(5)",
            "+852 9108 6623",
            "angela.lo@westislandstudios.example.com",
            "004-215-774890-009",
            "Ivan Lok-Yin Poon",
            "Y314159(2)",
            "+852 6902 1148",
            "ivan.poon@hku.example.hk",
            "Flat 4D, 4/F, Belcher Court, 55 Belcher's Street, Kennedy Town",
        ],
        expected_status="VERIFIED_CLEAN",
        expected_conflict_types=[],
        expected_worst_case_exposure=1000.0,
        what_if_queries=[
            WhatIfQuery(
                scenario_id=1,
                exit_month=2,
                notice_days=30,
                late_days=5,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=0.0,
            ),
            WhatIfQuery(
                scenario_id=2,
                exit_month=6,
                notice_days=30,
                late_days=12,
                expected_can_terminate_legally=True,
                expected_total_financial_loss=500.0,
            ),
            WhatIfQuery(
                scenario_id=3,
                exit_month=9,
                notice_days=15,
                late_days=25,
                expected_can_terminate_legally=False,
                expected_total_financial_loss=1000.0,
            ),
        ],
    ),
]
