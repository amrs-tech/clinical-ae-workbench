from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import httpx

from app.config import settings
from app.models.schemas import PubMedArticle


EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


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
            abstracts = self._parse_abstracts(fetch_response.text)
            articles: list[PubMedArticle] = []
            for pmid in ids:
                summary = summaries.get(pmid, {})
                pubdate = str(summary.get("pubdate", ""))
                year = pubdate[:4] if pubdate[:4].isdigit() else None
                articles.append(
                    PubMedArticle(
                        pmid=pmid,
                        title=summary.get("title") or "Untitled PubMed record",
                        journal=summary.get("fulljournalname") or summary.get("source"),
                        year=year,
                        abstract=abstracts.get(pmid),
                        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    )
                )
            return articles

    def _parse_abstracts(self, xml_text: str) -> dict[str, str]:
        root = ET.fromstring(xml_text)
        abstracts: dict[str, str] = {}
        for article in root.findall(".//PubmedArticle"):
            pmid = article.findtext(".//PMID")
            if not pmid:
                continue
            texts = [node.text.strip() for node in article.findall(".//AbstractText") if node.text]
            if texts:
                abstracts[pmid] = " ".join(texts)
        return abstracts
