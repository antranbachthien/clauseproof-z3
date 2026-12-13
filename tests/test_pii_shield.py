"""Comprehensive unit tests for Layer 1 Local PII Shield and Allowlist Preservation."""

from src.pii_shield import mask_pages, mask_text, rehydrate_text


def test_mask_all_six_pii_categories() -> None:
    raw = (
        "Landlord: Chan Tai Man\n"
        "Tenant: Ms. Wong Siu Ming\n"
        "HKID: A123456(7)\n"
        "Passport No.: P9876543\n"
        "Bank Account: 004-123-456789-888\n"
        "Phone: +852 9123 4567\n"
        "Email: chantaiman@example.com\n"
        "Premises: Flat 12B, 18/F, Harbour View Tower, 88 Gloucester Road, Wan Chai\n"
    )
    res = mask_text(raw, page_number=1)

    assert res.original_text == raw
    assert "Chan Tai Man" not in res.masked_text
    assert "Wong Siu Ming" not in res.masked_text
    assert "A123456(7)" not in res.masked_text
    assert "P9876543" not in res.masked_text
    assert "004-123-456789-888" not in res.masked_text
    assert "+852 9123 4567" not in res.masked_text
    assert "chantaiman@example.com" not in res.masked_text
    assert "Harbour View Tower" not in res.masked_text

    assert "[PERSON_1]" in res.masked_text
    assert "[PERSON_2]" in res.masked_text
    assert "[ID_NUMBER_1]" in res.masked_text
    assert "[ID_NUMBER_2]" in res.masked_text
    assert "[BANK_ACCOUNT_1]" in res.masked_text
    assert "[PHONE_1]" in res.masked_text
    assert "[EMAIL_1]" in res.masked_text
    assert "[ADDRESS_1]" in res.masked_text

    assert res.entity_counts == {
        "PERSON": 2,
        "ID_NUMBER": 2,
        "BANK_ACCOUNT": 1,
        "PHONE": 1,
        "EMAIL": 1,
        "ADDRESS": 1,
    }


def test_deterministic_placeholder_reuse() -> None:
    raw = (
        "Landlord: Mr. Chan Tai Man\n"
        "Email: owner@hklease.org\n"
        "Notice to Mr. Chan Tai Man shall be sent to owner@hklease.org.\n"
    )
    res = mask_text(raw, page_number=1)

    assert res.masked_text.count("[PERSON_1]") == 2
    assert "[PERSON_2]" not in res.masked_text
    assert res.masked_text.count("[EMAIL_1]") == 2
    assert "[EMAIL_2]" not in res.masked_text
    assert res.entity_counts["PERSON"] == 1
    assert res.entity_counts["EMAIL"] == 1


def test_rehydrate_text_roundtrip() -> None:
    raw = (
        "Lessor: Nguyen Van An\n"
        "Lessee: Tran Thi Binh\n"
        "Tel: +84 90 123 4567\n"
        "Email: an.nguyen@domain.vn\n"
        "IBAN: GB29 NWBK 6016 1331 9268 19\n"
        "Property Address: Room 5, Floor 3, Sunrise Building, 12 Le Loi Street\n"
    )
    res = mask_text(raw, page_number=2)
    assert "Nguyen Van An" not in res.masked_text
    assert "Tran Thi Binh" not in res.masked_text

    restored = rehydrate_text(res.masked_text, res.entities_masked)
    assert restored == raw


def test_mask_pages_cross_page_consistency() -> None:
    pages = [
        (1, "Landlord: David Lee\nEmail: david.lee@mail.com\nRent: HKD 20,000 per month."),
        (2, "Addendum signed by Mr. David Lee (HKID: B765432(1))."),
    ]
    res = mask_pages(pages)

    assert res.masked_text.count("[PERSON_1]") == 2
    assert "[PERSON_2]" not in res.masked_text
    assert "[EMAIL_1]" in res.masked_text
    assert "[ID_NUMBER_1]" in res.masked_text
    assert "HKD 20,000" in res.masked_text

    page_map = {e.entity_type: e.page_number for e in res.entities_masked}
    assert page_map["PERSON"] == 1
    assert page_map["ID_NUMBER"] == 2

    restored = rehydrate_text(res.masked_text, res.entities_masked)
    assert restored == res.original_text


def test_allowlist_preserves_financial_temporal_and_clause_refs() -> None:
    raw = (
        "Page 2 - Clause 4.2 & Addendum B\n"
        "Effective Date: 01 January 2027 for a fixed term of 12 months.\n"
        "Landlord: Ms. Alice Wong (HKID: C112233(4), Tel: +852 6123 9876)\n"
        "Monthly Rent is HKD 18,500 and Security Deposit is HK$37,000.\n"
        "Early exit requires 30 days written notice; late penalty is 15% per annum.\n"
        "Section 9 payment account: Account No. 888-999000-111.\n"
    )
    res = mask_text(raw, page_number=2)

    # PII must be masked
    assert "Alice Wong" not in res.masked_text
    assert "C112233(4)" not in res.masked_text
    assert "+852 6123 9876" not in res.masked_text
    assert "888-999000-111" not in res.masked_text
    assert "[PERSON_1]" in res.masked_text
    assert "[ID_NUMBER_1]" in res.masked_text
    assert "[PHONE_1]" in res.masked_text
    assert "[BANK_ACCOUNT_1]" in res.masked_text

    # Strict allowlist values must remain 100% intact
    allowlisted_tokens = [
        "HKD 18,500",
        "HK$37,000",
        "12 months",
        "30 days",
        "15%",
        "Clause 4.2",
        "Addendum B",
        "Page 2",
        "Section 9",
        "01 January 2027",
    ]
    for token in allowlisted_tokens:
        assert token in res.masked_text, f"Allowlisted token '{token}' was altered!"
