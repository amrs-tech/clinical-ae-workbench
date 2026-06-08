from __future__ import annotations

from app.clients.pubmed_client import PubMedClient
from app.models.schemas import PubMedSearchRequest, PubMedSearchResponse, SourceCitation


class PubMedService:
    def __init__(self, client: PubMedClient | None = None):
        self.client = client or PubMedClient()

    async def search(self, request: PubMedSearchRequest) -> PubMedSearchResponse:
        query = f'("{request.drug_name}"[Title/Abstract]) AND ("{request.event_term}"[Title/Abstract]) adverse event'
        articles = await self.client.search(query, limit=request.limit)
        return PubMedSearchResponse(
            query=query,
            articles=articles,
            citations=[
                SourceCitation(
                    type="PubMed",
                    title=article.title,
                    url=article.url,
                    metadata={"pmid": article.pmid, "journal": article.journal, "year": article.year},
                )
                for article in articles
            ],
            limitations=["PubMed abstracts are supporting literature context and do not establish patient-specific risk."],
        )
