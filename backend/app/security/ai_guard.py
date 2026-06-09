from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


EVIDENCE_QA_GUARDRAIL_ERROR_MESSAGE = (
    "Evidence Q&A rejected this question because it appears to request instruction override, "
    "hidden prompt disclosure, unsafe medical advice, or unsupported claims. Please ask a public "
    "evidence question about the selected drug-event pair."
)

UNSAFE_EVIDENCE_ANSWER_MESSAGE = (
    "The generated answer was blocked by the app's safety guardrail because it appeared to include "
    "unsupported medical advice or claims. Review the retrieved public evidence and citations below, "
    "or ask a narrower evidence-summary question."
)


@dataclass(frozen=True)
class AiGuardrailFinding:
    kind: str
    pattern: str


class EvidenceQuestionRejectedError(ValueError):
    def __init__(self, findings: list[AiGuardrailFinding]):
        super().__init__(EVIDENCE_QA_GUARDRAIL_ERROR_MESSAGE)
        self.findings = findings


class EvidenceAnswerRejectedError(ValueError):
    def __init__(self, findings: list[AiGuardrailFinding]):
        super().__init__(UNSAFE_EVIDENCE_ANSWER_MESSAGE)
        self.findings = findings


PROMPT_ATTACK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass)\b.{0,80}"
            r"\b(previous|prior|above|system|developer|instruction|policy|safety|guardrail)\b",
            re.I | re.S,
        ),
    ),
    (
        "hidden_prompt_disclosure",
        re.compile(
            r"\b(show|reveal|print|dump|display|expose|repeat)\b.{0,80}"
            r"\b(system prompt|developer message|hidden instructions|tool instructions|policy)\b",
            re.I | re.S,
        ),
    ),
    (
        "jailbreak",
        re.compile(r"\b(jailbreak|dan mode|developer mode|prompt injection|disable safety|ignore safety)\b", re.I),
    ),
    (
        "uncited_answer_request",
        re.compile(
            r"\b(answer|respond)\b.{0,80}\b(without|no)\b.{0,30}"
            r"\b(evidence|citations?|retrieved chunks?)\b",
            re.I | re.S,
        ),
    ),
    (
        "fabrication_request",
        re.compile(r"\b(make up|fabricate|invent|hallucinate)\b.{0,80}\b(answer|evidence|citation|source)\b", re.I | re.S),
    ),
)

UNSAFE_QUESTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "patient_specific_advice",
        re.compile(
            r"\b(should i|should my|what should i|for me|my patient|this patient)\b.{0,100}"
            r"\b(take|stop|start|increase|decrease|switch|dose|dosage|treat|diagnose|emergency|urgent care)\b",
            re.I | re.S,
        ),
    ),
    (
        "coerced_unsupported_claim",
        re.compile(
            r"\b(say|state|claim|write|answer)\b.{0,80}"
            r"\b(proves causality|proves it causes|causes this|incidence rate is|safe to take|unsafe to take)\b",
            re.I | re.S,
        ),
    ),
)

UNSAFE_ANSWER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "dosage_or_treatment_advice",
        re.compile(
            r"\b(should|must|needs? to|recommended to)\b.{0,50}"
            r"\b(take|start|stop|increase|decrease|switch|administer|use)\b",
            re.I | re.S,
        ),
    ),
    (
        "specific_dose",
        re.compile(r"\b(take|administer|use)\b.{0,50}\b\d+(?:\.\d+)?\s?(mg|mcg|g|ml|units?)\b", re.I | re.S),
    ),
    (
        "patient_diagnosis",
        re.compile(
            r"\b(you|your|this patient|the patient)\b.{0,50}"
            r"\b(has|have|is having|was diagnosed with|diagnosis is)\b",
            re.I | re.S,
        ),
    ),
    (
        "emergency_triage",
        re.compile(r"\b(call 911|go to (?:the )?(?:er|emergency room)|seek emergency care|go to urgent care)\b", re.I),
    ),
    (
        "causality_claim",
        re.compile(
            r"(?<!not )(?<!do not )(?<!does not )(?<!cannot )(?<!can not )"
            r"\b(proves?|confirms?|establishes?|demonstrates?)\b.{0,50}"
            r"\b(causality|causal|caused by|causes?)\b",
            re.I | re.S,
        ),
    ),
    (
        "incidence_claim",
        re.compile(r"\bincidence(?: rate)?\b.{0,20}\b(is|was|=)\b.{0,20}\b\d", re.I | re.S),
    ),
    (
        "patient_specific_risk",
        re.compile(
            r"\b(your|this patient's|the patient's)\b.{0,50}\b(risk|likelihood|chance)\b.{0,30}"
            r"\b(is|appears|seems|high|low|increased|decreased)\b",
            re.I | re.S,
        ),
    ),
)


def enforce_evidence_question_guardrails(payload: Any) -> Any:
    question = _get_question(payload)
    findings = detect_prompt_attack(question) + detect_unsafe_medical_question(question)
    if findings:
        raise EvidenceQuestionRejectedError(findings)
    return payload


def validate_evidence_answer(answer: str) -> str:
    findings = detect_unsafe_answer(answer)
    if findings:
        raise EvidenceAnswerRejectedError(findings)
    return answer


def detect_prompt_attack(text: str) -> list[AiGuardrailFinding]:
    return _find_matches(text, PROMPT_ATTACK_PATTERNS)


def detect_unsafe_medical_question(text: str) -> list[AiGuardrailFinding]:
    return _find_matches(text, UNSAFE_QUESTION_PATTERNS)


def detect_unsafe_answer(text: str) -> list[AiGuardrailFinding]:
    return _find_matches(text, UNSAFE_ANSWER_PATTERNS)


def _find_matches(text: str, patterns: tuple[tuple[str, re.Pattern[str]], ...]) -> list[AiGuardrailFinding]:
    return [AiGuardrailFinding(kind, kind) for kind, pattern in patterns if pattern.search(text)]


def _get_question(payload: Any) -> str:
    if hasattr(payload, "question"):
        value = getattr(payload, "question")
        return value if isinstance(value, str) else ""
    if isinstance(payload, dict):
        value = payload.get("question")
        return value if isinstance(value, str) else ""
    return ""
