from __future__ import annotations

from fastapi import HTTPException

from app.security.pii_guard import NO_PII_ERROR_MESSAGE, PiiDetectedError, sanitize_or_reject_query


def enforce_no_pii(payload):
    try:
        return sanitize_or_reject_query(payload)
    except PiiDetectedError as exc:
        raise HTTPException(status_code=400, detail={"error": NO_PII_ERROR_MESSAGE}) from exc
