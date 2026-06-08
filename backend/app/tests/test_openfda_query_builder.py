from __future__ import annotations

from app.clients.openfda_client import FIELD_MAP, build_count_params, build_event_search, normalize_count_rows


def test_builds_drug_and_event_query():
    query = build_event_search("semaglutide", "pancreatitis")
    assert 'patient.drug.medicinalproduct:"SEMAGLUTIDE"' in query
    assert 'patient.reaction.reactionmeddrapt:"PANCREATITIS"' in query
    assert " AND " in query


def test_builds_filters_with_safe_fields():
    query = build_event_search(
        "metformin",
        "lactic acidosis",
        date_from="2024-01-01",
        date_to="2024-12-31",
        sex="female",
        age_bucket="adult",
        country="US",
        seriousness="serious",
    )
    assert "receivedate:[20240101 TO 20241231]" in query
    assert 'patient.patientsex:"2"' in query
    assert 'patient.patientagegroup:"5"' in query
    assert 'occurcountry:"US"' in query
    assert 'serious:"1"' in query


def test_count_params_use_mapped_field():
    params = build_count_params("x", FIELD_MAP["reaction_exact"], limit=5)
    assert params == {"search": "x", "count": "patient.reaction.reactionmeddrapt.exact", "limit": 5}


def test_year_counts_are_grouped_by_year():
    rows = normalize_count_rows(
        [{"term": "20240101", "count": 2}, {"term": "20240302", "count": 3}, {"term": "20250101", "count": 1}],
        year_mode=True,
    )
    assert rows == [{"label": "2024", "count": 5}, {"label": "2025", "count": 1}]
