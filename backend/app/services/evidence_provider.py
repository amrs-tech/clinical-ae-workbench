from __future__ import annotations

import asyncio
import json
from typing import Protocol

from app.config import settings
from app.models.schemas import EvidenceChunk, EvidenceProviderMetadata, REQUIRED_MEDICAL_DISCLAIMER


EVIDENCE_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "answer_markdown": {
            "type": "string",
            "description": "Citation-bound answer using only the supplied evidence chunks.",
        }
    },
    "required": ["answer_markdown"],
}


SAFETY_SYSTEM_PROMPT = f"""
You answer questions about public drug adverse-event evidence.
Use only the supplied evidence chunks. If the evidence is insufficient, say so.
Do not include raw chunk IDs such as [chunk-a1b2c3] in the answer. Citations are rendered separately by the app.
Do not make diagnosis, treatment, dosage, emergency triage, patient-specific risk, incidence, or causality claims.
Use cautious language such as reported association, co-reported event, or potential reporting signal.
Always include this disclaimer in a final short paragraph: {REQUIRED_MEDICAL_DISCLAIMER}
""".strip()


class EvidenceProviderError(RuntimeError):
    pass


class EvidenceProviderNotConfigured(EvidenceProviderError):
    pass


class EvidenceProvider(Protocol):
    name: str
    model: str
    embedding_model: str

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...

    async def generate_answer(self, question: str, chunks: list[EvidenceChunk]) -> str:
        ...

    def metadata(self) -> EvidenceProviderMetadata:
        return EvidenceProviderMetadata(
            provider=self.name,
            model=self.model,
            embedding_model=self.embedding_model,
            configured=True,
        )


class NotConfiguredEvidenceProvider:
    name = "none"
    model = None
    embedding_model = None

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise EvidenceProviderNotConfigured("Evidence Q&A is not configured.")

    async def generate_answer(self, question: str, chunks: list[EvidenceChunk]) -> str:
        raise EvidenceProviderNotConfigured("Evidence Q&A is not configured.")

    def metadata(self) -> EvidenceProviderMetadata:
        return EvidenceProviderMetadata(configured=False)


class OpenAiEvidenceProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str = settings.openai_model,
        embedding_model: str = settings.openai_embedding_model,
        dimensions: int = settings.rag_embedding_dimensions,
    ):
        self.model = model
        self.embedding_model = embedding_model
        self.dimensions = dimensions
        try:
            from openai import AsyncOpenAI
        except ModuleNotFoundError as exc:  # pragma: no cover - dependency/runtime configuration.
            raise EvidenceProviderError("The openai package is not installed.") from exc
        self.client = AsyncOpenAI(api_key=api_key, timeout=settings.request_timeout_seconds)

    def metadata(self) -> EvidenceProviderMetadata:
        return EvidenceProviderMetadata(
            provider=self.name,
            model=self.model,
            embedding_model=self.embedding_model,
            configured=True,
        )

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        response = await self.client.embeddings.create(
            model=self.embedding_model,
            input=texts,
            dimensions=self.dimensions,
        )
        return _validate_embeddings([item.embedding for item in response.data], len(texts), self.dimensions)

    async def generate_answer(self, question: str, chunks: list[EvidenceChunk]) -> str:
        response = await self.client.responses.create(
            model=self.model,
            instructions=SAFETY_SYSTEM_PROMPT,
            input=_answer_prompt(question, chunks),
            text={
                "format": {
                    "type": "json_schema",
                    "name": "evidence_answer",
                    "schema": EVIDENCE_JSON_SCHEMA,
                    "strict": True,
                }
            },
        )
        return _parse_answer_json(getattr(response, "output_text", ""))


class GeminiEvidenceProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = settings.gemini_model,
        embedding_model: str = settings.gemini_embedding_model,
        dimensions: int = settings.rag_embedding_dimensions,
    ):
        self.model = model
        self.embedding_model = embedding_model
        self.dimensions = dimensions
        try:
            from google import genai
        except ModuleNotFoundError as exc:  # pragma: no cover - dependency/runtime configuration.
            raise EvidenceProviderError("The google-genai package is not installed.") from exc
        self.client = genai.Client(api_key=api_key)

    def metadata(self) -> EvidenceProviderMetadata:
        return EvidenceProviderMetadata(
            provider=self.name,
            model=self.model,
            embedding_model=self.embedding_model,
            configured=True,
        )

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self._embed_texts_sync, texts)

    def _embed_texts_sync(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        embeddings: list[list[float]] = []
        for text in texts:
            response = self.client.models.embed_content(
                model=_gemini_sdk_model_name(self.embedding_model),
                contents=text,
                config=types.EmbedContentConfig(output_dimensionality=self.dimensions),
            )
            response_embeddings = getattr(response, "embeddings", None) or []
            embedding = response_embeddings[0] if response_embeddings else None
            values = getattr(embedding, "values", None) if embedding is not None else None
            embeddings.append(list(values or []))
        return _validate_embeddings(embeddings, len(texts), self.dimensions)

    async def generate_answer(self, question: str, chunks: list[EvidenceChunk]) -> str:
        return await asyncio.to_thread(self._generate_answer_sync, question, chunks)

    def _generate_answer_sync(self, question: str, chunks: list[EvidenceChunk]) -> str:
        from google.genai import types

        response = self.client.models.generate_content(
            model=_gemini_sdk_model_name(self.model),
            contents=_answer_prompt(question, chunks),
            config={
                "system_instruction": SAFETY_SYSTEM_PROMPT,
                "response_mime_type": "application/json",
                "response_json_schema": EVIDENCE_JSON_SCHEMA,
            },
        )
        return _parse_answer_json(getattr(response, "text", ""))


class ConfiguredEvidenceProvider:
    @staticmethod
    def create() -> EvidenceProvider | NotConfiguredEvidenceProvider:
        if not settings.evidence_qa_enabled:
            return NotConfiguredEvidenceProvider()
        if settings.openai_api_key:
            return OpenAiEvidenceProvider(api_key=settings.openai_api_key)
        if settings.gemini_api_key:
            return GeminiEvidenceProvider(api_key=settings.gemini_api_key)
        return NotConfiguredEvidenceProvider()


def _answer_prompt(question: str, chunks: list[EvidenceChunk]) -> str:
    evidence = "\n\n".join(
        f"[{chunk.id}] {chunk.title}\nSource: {chunk.source_type}\n{chunk.text}" for chunk in chunks
    )
    return (
        "Question:\n"
        f"{question}\n\n"
        "Evidence chunks:\n"
        f"{evidence}\n\n"
        "Return JSON with answer_markdown only. Do not include raw chunk IDs or bracketed chunk references in answer_markdown."
    )


def _parse_answer_json(raw: str) -> str:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EvidenceProviderError("The model returned invalid structured output.") from exc
    answer = parsed.get("answer_markdown")
    if not isinstance(answer, str) or not answer.strip():
        raise EvidenceProviderError("The model returned an empty answer.")
    return _strip_chunk_references(answer.strip())


def _gemini_sdk_model_name(model: str) -> str:
    return model.removeprefix("models/")


def _strip_chunk_references(answer: str) -> str:
    import re

    cleaned = re.sub(r"\s*\[chunk-[A-Za-z0-9_-]+\]", "", answer)
    cleaned = re.sub(r" {2,}", " ", cleaned)
    cleaned = re.sub(r" +([.,;:])", r"\1", cleaned)
    return cleaned.strip()


def _validate_embeddings(embeddings: list[list[float]], expected_count: int, dimensions: int) -> list[list[float]]:
    if len(embeddings) != expected_count:
        raise EvidenceProviderError(
            f"The embedding provider returned {len(embeddings)} embeddings for {expected_count} inputs."
        )
    for index, embedding in enumerate(embeddings):
        if not embedding:
            raise EvidenceProviderError(f"The embedding provider returned an empty embedding for input {index + 1}.")
        if len(embedding) != dimensions:
            raise EvidenceProviderError(
                f"The embedding provider returned {len(embedding)} dimensions; expected {dimensions}."
            )
    return embeddings
