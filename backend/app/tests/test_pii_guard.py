from __future__ import annotations

import pytest

from app.security.pii_guard import PiiDetectedError, contains_pii, sanitize_or_reject_query


@pytest.mark.parametrize(
    "text",
    [
        "semaglutide",
        "pancreatitis",
        "metformin lactic acidosis",
        "compare semaglutide nausea",
    ],
)
def test_allows_public_drug_event_terms(text):
    assert contains_pii(text) is False
    assert sanitize_or_reject_query({"drug_name": text}) == {"drug_name": text}


@pytest.mark.parametrize(
    "text",
    [
        "user@example.com",
        "Call 555-123-4567 about semaglutide",
        "SSN 123-45-6789",
        "1234 5678 9012",
        "MRN: A12345",
        "DOB: 1980-01-01",
        "patient name: Jane Doe",
        "address: 123 Main Street",
        "insurance ID: ZX999",
    ],
)
def test_rejects_pii_patterns(text):
    assert contains_pii(text) is True
    with pytest.raises(PiiDetectedError):
        sanitize_or_reject_query({"query": text})


def test_rejects_nested_payload_pii():
    payload = {"drug_name": "semaglutide", "filters": {"note": "email: patient@example.com"}}
    with pytest.raises(PiiDetectedError):
        sanitize_or_reject_query(payload)
