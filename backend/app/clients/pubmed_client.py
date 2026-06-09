from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings
from app.models.schemas import PubMedArticle


EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


@dataclass(frozen=True)
class FetchedPubMedArticle:
    title: str | None = None
    journal: str | None = None
    year: str | None = None
    abstract: str | None = None


class PubMedClient:
    def __init__(self, timeout: float = settings.request_timeout_seconds):
        self.timeout = timeout

    def _base_params(self) -> dict[str, str]:
        params = {"tool": settings.ncbi_tool}
        if settings.ncbi_email:
            params["email"] = settings.ncbi_email
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key
        return params

    async def search(self, query: str, limit: int = 10) -> list[PubMedArticle]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            search_params: dict[str, Any] = {
                "db": "pubmed",
                "term": query,
                "retmode": "json",
                "retmax": limit,
                "sort": "relevance",
                **self._base_params(),
            }
            search_response = await client.get(f"{EUTILS_BASE}/esearch.fcgi", params=search_params)
            search_response.raise_for_status()
            ids = search_response.json().get("esearchresult", {}).get("idlist", [])
            if not ids:
                return []
            summary_response = await client.get(
                f"{EUTILS_BASE}/esummary.fcgi",
                params={"db": "pubmed", "id": ",".join(ids), "retmode": "json", **self._base_params()},
            )
            summary_response.raise_for_status()
            summaries = summary_response.json().get("result", {})
            fetch_response = await client.get(
                f"{EUTILS_BASE}/efetch.fcgi",
                params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml", **self._base_params()},
            )
            fetch_response.raise_for_status()
            fetched_articles = self._parse_fetch_articles(fetch_response.text)
            articles: list[PubMedArticle] = []
            for pmid in ids:
                summary = summaries.get(pmid, {})
                fetched = fetched_articles.get(pmid, FetchedPubMedArticle())
                pubdate = _string_value(summary.get("pubdate"))
                year = pubdate[:4] if pubdate[:4].isdigit() else None
                title = _string_value(summary.get("title")) or fetched.title or "Untitled PubMed record"
                journal = _string_value(summary.get("fulljournalname")) or _string_value(summary.get("source")) or fetched.journal
                articles.append(
                    PubMedArticle(
                        pmid=pmid,
                        title=title,
                        journal=journal,
                        year=year or fetched.year,
                        abstract=fetched.abstract,
                        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    )
                )
            return articles

    def _parse_fetch_articles(self, xml_text: str) -> dict[str, FetchedPubMedArticle]:
        root = ET.fromstring(xml_text)
        articles: dict[str, FetchedPubMedArticle] = {}
        for article in root.findall(".//PubmedArticle"):
            pmid = article.findtext(".//PMID")
            if not pmid:
                continue
            abstract_parts = [_node_text(node) for node in article.findall(".//AbstractText")]
            abstract = " ".join(part for part in abstract_parts if part) or None
            articles[pmid] = FetchedPubMedArticle(
                title=_node_text(article.find(".//ArticleTitle")) or None,
                journal=(
                    _node_text(article.find(".//Journal/Title"))
                    or _node_text(article.find(".//Journal/ISOAbbreviation"))
                    or None
                ),
                year=_publication_year(article),
                abstract=abstract,
            )
        return articles

    def _parse_abstracts(self, xml_text: str) -> dict[str, str]:
        return {
            pmid: article.abstract
            for pmid, article in self._parse_fetch_articles(xml_text).items()
            if article.abstract
        }


def _node_text(node: ET.Element | None) -> str:
    if node is None:
        return ""
    return " ".join(" ".join(node.itertext()).split())


def _publication_year(article: ET.Element) -> str | None:
    for path in (
        ".//Journal/JournalIssue/PubDate/Year",
        ".//ArticleDate/Year",
        ".//PubmedData/History/PubMedPubDate/Year",
    ):
        year = article.findtext(path)
        if year and year.isdigit():
            return year
    medline_date = article.findtext(".//Journal/JournalIssue/PubDate/MedlineDate")
    if medline_date:
        for token in medline_date.replace("-", " ").split():
            if len(token) == 4 and token.isdigit():
                return token
    return None


def _string_value(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
