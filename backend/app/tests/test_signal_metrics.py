from __future__ import annotations

from app.services.signal_service import compute_metrics, safe_prr, safe_ror


def test_signal_metrics_normal_case():
    prr, ror = compute_metrics(a=20, b=80, c=40, d=860)
    assert prr == 4.5
    assert ror == 5.375


def test_signal_metrics_handle_zero_division():
    assert safe_prr(a=0, b=0, c=10, d=20) is None
    assert safe_prr(a=10, b=20, c=0, d=30) is None
    assert safe_ror(a=10, b=0, c=5, d=100) is None
    assert safe_ror(a=10, b=5, c=0, d=100) is None
    assert safe_ror(a=10, b=5, c=5, d=0) is None
