"""Reproducible generator for 3 realistic multi-page Hong Kong residential tenancy samples."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz  # type: ignore[no-redef]


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"


SAMPLES: Dict[str, List[str]] = {
    "sample_1_conflict_break_deposit": [
        # PAGE 1
        "\n".join(
            [
                "RESIDENTIAL TENANCY AGREEMENT (SAMPLE 1 - CONFLICTING CLAUSES)",
                "Date of Agreement: 15 August 2026",
                "",
                "PARTIES AND PREMISES",
                "Landlord: Mr. David Wing-Kit Chan",
                "HKID No.: A123456(7)",
                "Phone: +852 9123 4567",
                "Email: david.chan@hkproperty.example.com",
                "Bank: HSBC Hong Kong",
                "Bank Account No.: 004-812-345678-001",
                "",
                "Tenant: Ms. Emily Siu-Ling Wong",
                "HKID No.: C654321(A)",
                "Phone: +852 9876 5432",
                "Email: emily.wong@student.example.hk",
                "",
                "Premises: Flat 12B, 12/F, Harbour View Tower, 88 Connaught Rd W, HK",
                "",
                "CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT",
                "The Landlord lets and the Tenant takes the Premises for a fixed",
                "term of 12 months commencing on 1 September 2026 and ending on",
                "31 August 2027. The monthly rent shall be HKD 18,000 per month,",
                "payable in advance on the 1st day of each calendar month.",
                "Upon signing this Agreement, the Tenant shall pay a security",
                "deposit equal to 2 months rent (HKD 36,000) to be held by the",
                "Landlord against breach of any covenant herein.",
                "",
                "CLAUSE 2.1 - PAYMENT METHOD",
                "All monthly rent payments shall be transferred to the Landlord's",
                "designated bank account stated above on or before the due date.",
                "",
                "CLAUSE 3.1 - UTILITIES AND MANAGEMENT FEES",
                "The Tenant shall pay all charges for electricity, water, gas, and",
                "telecommunications consumed at the Premises during the tenancy.",
            ]
        ),
        # PAGE 2
        "\n".join(
            [
                "CLAUSE 4.1 - STRICT LOCK-IN PERIOD",
                "The first twelve (12) months of this tenancy constitute a strict",
                "lock-in period. Early termination by the Tenant before Month 12",
                "is strictly prohibited under any circumstances, and the Tenant",
                "shall remain liable for the full term.",
                "",
                "CLAUSE 4.2 - TENANT BREAK CLAUSE",
                "Notwithstanding Clause 4.1, the Tenant shall be entitled to",
                "terminate this tenancy early starting from Month 6 onwards by",
                "serving 30 days prior written notice to the Landlord and paying",
                "an early termination penalty equal to 1 month rent (HKD 18,000).",
                "Upon satisfaction of these conditions and vacant handover of the",
                "Premises, the Landlord shall refund 100% of the security deposit",
                "in full within 14 days.",
                "",
                "CLAUSE 5.1 - QUIET ENJOYMENT AND USE",
                "The Premises shall be used solely for private residential",
                "occupation by the Tenant. Subletting or assigning the Premises",
                "without prior written consent of the Landlord is prohibited.",
            ]
        ),
        # PAGE 3
        "\n".join(
            [
                "ADDENDUM A - SPECIAL EARLY TERMINATION & DEPOSIT FORFEITURE",
                "Notwithstanding any other provision in this Agreement, if the",
                "Tenant terminates the tenancy before Month 12 for any reason,",
                "the Tenant shall automatically forfeit 100% of the security",
                "deposit (HKD 36,000) AND must provide at least 60 days prior",
                "written notice before the intended vacating date.",
                "",
                "CLAUSE 6.1 - GOVERNING LAW",
                "This Agreement shall be governed by and construed in accordance",
                "with the laws of the Hong Kong Special Administrative Region.",
                "",
                "IN WITNESS WHEREOF the parties have executed this Agreement.",
                "",
                "Signed by Landlord: Mr. David Wing-Kit Chan",
                "Date: 15 August 2026",
                "",
                "Signed by Tenant: Ms. Emily Siu-Ling Wong",
                "Date: 15 August 2026",
            ]
        ),
    ],
    "sample_2_traps_renewal_latefee": [
        # PAGE 1
        "\n".join(
            [
                "RESIDENTIAL TENANCY AGREEMENT (SAMPLE 2 - FINANCIAL TRAPS)",
                "Date of Agreement: 20 August 2026",
                "",
                "PARTIES AND PREMISES",
                "Landlord: Mr. Kenneth Ho-Yin Leung",
                "HKID No.: B234567(8)",
                "Phone: +852 6234 5678",
                "Email: kenneth.leung@kowloonhomes.example.com",
                "Bank: Bank of China (Hong Kong)",
                "Bank Account No.: 012-875-203948-002",
                "",
                "Tenant: Ms. Rachel Ka-Yan Lam",
                "HKID No.: D765432(1)",
                "Phone: +852 6789 4321",
                "Email: rachel.lam@cityu.example.hk",
                "",
                "Premises: Flat 8A, 8/F, Festival Court, 22 Tat Chee Ave, Kowloon",
                "",
                "CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT",
                "The Landlord lets the Premises for a fixed term of 12 months",
                "starting on 1 September 2026 at a monthly rent of HKD 20,000",
                "per month. The Tenant shall pay a security deposit of 2 months",
                "rent (HKD 40,000) upon signing this Agreement.",
                "",
                "CLAUSE 2.1 - PAYMENT AND RECEIPTS",
                "Monthly rent is payable on the 1st day of each month via bank",
                "transfer to the Landlord's designated bank account listed above.",
            ]
        ),
        # PAGE 2
        "\n".join(
            [
                "CLAUSE 4.1 - FIXED TERM LOCK-IN",
                "This tenancy is granted for a fixed term of 12 months. Early",
                "termination by the Tenant before Month 12 is not permitted.",
                "",
                "CLAUSE 7.1 - AUTOMATIC RENEWAL AND RENT ESCALATION",
                "Unless the Tenant delivers at least 90 days prior written",
                "opt-out notice before expiry of the term, this tenancy shall",
                "automatically renew for a further 12 months with an automatic",
                "12% monthly rent increase (to HKD 22,400 per month).",
                "",
                "CLAUSE 8.2 - UNCAPPED LATE PAYMENT FEE",
                "If rent remains unpaid after a 3 days grace period from the due",
                "date, the Tenant shall pay an uncapped daily late fee of",
                "HKD 400 per day for every overdue day until settled in full,",
                "with no maximum cap on total accrued late fees.",
            ]
        ),
        # PAGE 3
        "\n".join(
            [
                "CLAUSE 9.1 - ROUTINE MAINTENANCE",
                "The Tenant shall keep the interior of the Premises, fixtures,",
                "and electrical appliances in clean and tenantable condition,",
                "fair wear and tear excepted.",
                "",
                "CLAUSE 10.4 - DISCRETIONARY DEDUCTIONS",
                "Landlord may deduct reasonable administrative and refurbishment",
                "charges at Landlord's sole discretion from the security deposit",
                "upon termination or expiry of the tenancy.",
                "",
                "IN WITNESS WHEREOF the parties have signed below.",
                "",
                "Signed by Landlord: Mr. Kenneth Ho-Yin Leung",
                "Date: 20 August 2026",
                "",
                "Signed by Tenant: Ms. Rachel Ka-Yan Lam",
                "Date: 20 August 2026",
            ]
        ),
    ],
    "sample_3_clean_fair_contract": [
        # PAGE 1
        "\n".join(
            [
                "RESIDENTIAL TENANCY AGREEMENT (SAMPLE 3 - CLEAN FAIR CONTRACT)",
                "Date of Agreement: 25 August 2026",
                "",
                "PARTIES AND PREMISES",
                "Landlord: Mrs. Grace Mei-Ling Cheung",
                "HKID No.: E345678(9)",
                "Phone: +852 5111 2233",
                "Email: grace.cheung@islandflats.example.com",
                "Bank: Hang Seng Bank",
                "Bank Account No.: 024-510-998877-003",
                "",
                "Tenant: Mr. Jason Tsz-Hin Kwok",
                "HKID No.: G876543(2)",
                "Phone: +852 5444 6677",
                "Email: jason.kwok@hku.example.hk",
                "",
                "Premises: Flat 5C, 5/F, Mid-Levels Garden, 15 Caine Rd, Central",
                "",
                "CLAUSE 1.1 - TERM, RENT, AND SECURITY DEPOSIT",
                "The Landlord lets the Premises for a fixed term of 12 months",
                "commencing 1 September 2026 at a monthly rent of HKD 16,000 per",
                "month. Upon signing, the Tenant shall place a security deposit",
                "of 2 months rent (HKD 32,000) refundable at the end of tenancy.",
                "",
                "CLAUSE 2.1 - UTILITIES",
                "The Tenant shall settle all metered water, electricity, and gas",
                "charges incurred during occupation.",
            ]
        ),
        # PAGE 2
        "\n".join(
            [
                "CLAUSE 4.1 - INITIAL LOCK-IN PERIOD",
                "Early termination by the Tenant is prohibited during the initial",
                "five months (before Month 6) of the tenancy term.",
                "",
                "CLAUSE 4.2 - MUTUAL BREAK CLAUSE",
                "From Month 6 onwards, the Tenant may terminate this tenancy early",
                "by giving 30 days prior written notice and paying an early exit",
                "fee of 1 month rent (HKD 16,000). Upon vacant handover, the",
                "Landlord shall refund 100% of the security deposit in full.",
                "",
                "CLAUSE 6.1 - OPTIONAL RENEWAL TERMS",
                "There is no automatic renewal of this tenancy (auto_renew is",
                "disabled). Any extension requires mutual written consent at least",
                "30 days prior to expiry, with any proposed rent increase fixed",
                "at 5% and subject to an agreed maximum cap of 10%.",
            ]
        ),
        # PAGE 3
        "\n".join(
            [
                "CLAUSE 7.1 - CAPPED LATE PAYMENT FEE",
                "Rent enjoys a 5 days grace period after the monthly due date.",
                "If rent remains unpaid thereafter, a daily late fee of HKD 150",
                "per day shall apply, strictly capped at a maximum of HKD 2,000",
                "per overdue month.",
                "",
                "CLAUSE 8.1 - TRANSPARENT HANDOVER",
                "Upon termination, the Tenant shall return all keys and settle",
                "verified metered utility bills. No arbitrary or discretionary",
                "deductions may be made from the security deposit.",
                "",
                "IN WITNESS WHEREOF the parties have signed this Agreement.",
                "",
                "Signed by Landlord: Mrs. Grace Mei-Ling Cheung",
                "Date: 25 August 2026",
                "",
                "Signed by Tenant: Mr. Jason Tsz-Hin Kwok",
                "Date: 25 August 2026",
            ]
        ),
    ],
}


def generate_all_samples(output_dir: Path = SAMPLES_DIR) -> List[Path]:
    """Write .txt and .pdf versions of all 3 sample contracts to output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written_files: List[Path] = []

    for stem, pages in SAMPLES.items():
        # Write .txt with explicit --- PAGE X --- markers
        txt_sections = [
            f"--- PAGE {idx} ---\n{page_text}"
            for idx, page_text in enumerate(pages, start=1)
        ]
        txt_path = output_dir / f"{stem}.txt"
        txt_path.write_text("\n\n".join(txt_sections) + "\n", encoding="utf-8")
        written_files.append(txt_path)

        # Write multi-page A4 PDF using insert_textbox
        pdf_path = output_dir / f"{stem}.pdf"
        doc = fitz.open()
        try:
            page_rect = fitz.Rect(50, 50, 545, 792)  # A4 (595x842) with 50pt margin
            for idx, page_text in enumerate(pages, start=1):
                page = doc.new_page(width=595, height=842)
                rc = page.insert_textbox(
                    page_rect,
                    page_text,
                    fontsize=10.5,
                    fontname="helv",
                )
                assert rc >= 0, (
                    f"Text overflowed textbox on {stem}.pdf page {idx} (rc={rc})"
                )
            doc.save(str(pdf_path))
        finally:
            doc.close()
        written_files.append(pdf_path)

    return written_files


if __name__ == "__main__":
    files = generate_all_samples()
    for f in files:
        print(f"Generated: {f.relative_to(PROJECT_ROOT)}")
