from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


NO_PII_ERROR_MESSAGE = (
    "This app does not accept PHI or PII. Please remove patient-identifying "
    "information and submit only drug/adverse-event terms."
)


@dataclass(frozen=True)
class PiiFinding:
    kind: str
    pattern: str


class PiiDetectedError(ValueError):
    def __init__(self, findings: list[PiiFinding]):
        super().__init__(NO_PII_ERROR_MESSAGE)
        self.findings = findings


PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    (
        "phone",
        re.compile(
            r"(?<!\d)(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?!\d)"
        ),
    ),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("aadhaar_like", re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")),
    (
        "phi_label",
        re.compile(
            r"\b("
            r"patient\s+name|dob|date\s+of\s+birth|mrn|medical\s+record\s+number|"
            r"insurance\s*(?:id|number)|hospital\s*(?:id|number)|aadhaar|ssn|"
            r"address|phone|email"
            r")\b\s*[:#-]?",
            re.I,
        ),
    ),
    (
        "address_like",
        re.compile(
            r"\b\d{1,6}\s+[A-Za-z0-9.'-]+(?:\s+[A-Za-z0-9.'-]+){0,4}\s+"
            r"(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|boulevard|blvd|way|court|ct)\b",
            re.I,
        ),
    ),
)


def _iter_text(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        texts: list[str] = []
        for item in value.values():
            texts.extend(_iter_text(item))
        return texts
    if isinstance(value, Sequence) and not isinstance(value, bytes | bytearray):
        texts = []
        for item in value:
            texts.extend(_iter_text(item))
        return texts
    if hasattr(value, "model_dump"):
        return _iter_text(value.model_dump())
    return []


def pii_findings(text: str) -> list[PiiFinding]:
    findings: list[PiiFinding] = []
    for kind, pattern in PII_PATTERNS:
        if pattern.search(text):
            findings.append(PiiFinding(kind=kind, pattern=kind))
    return findings


def contains_pii(text: str) -> bool:
    return bool(pii_findings(text))


def sanitize_or_reject_query(payload: Any) -> Any:
    findings: list[PiiFinding] = []
    for text in _iter_text(payload):
        findings.extend(pii_findings(text))
    if findings:
        raise PiiDetectedError(findings)
    return payload
