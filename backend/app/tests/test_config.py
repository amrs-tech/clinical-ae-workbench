from __future__ import annotations

from app.config import normalize_database_url


def test_normalize_database_url_uses_psycopg_for_plain_postgresql_url():
    database_url = "postgresql://user:pass@example.com:5432/app_db"

    normalized = normalize_database_url(database_url)

    assert normalized == "postgresql+psycopg://user:pass@example.com:5432/app_db"


def test_normalize_database_url_uses_psycopg_for_plain_postgres_url():
    database_url = "postgres://user:pass@example.com:5432/app_db"

    normalized = normalize_database_url(database_url)

    assert normalized == "postgresql+psycopg://user:pass@example.com:5432/app_db"


def test_normalize_database_url_keeps_explicit_driver_url():
    database_url = "postgresql+psycopg://user:pass@example.com:5432/app_db"

    normalized = normalize_database_url(database_url)

    assert normalized == database_url
