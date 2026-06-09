from __future__ import annotations

from app.clients.pubmed_client import PubMedClient


def test_parse_fetch_articles_extracts_title_journal_year_and_abstract():
    xml = """
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <PMID>1387251</PMID>
          <Article>
            <Journal>
              <JournalIssue>
                <PubDate>
                  <Year>1992</Year>
                </PubDate>
              </JournalIssue>
              <Title>Clinical Therapeutics</Title>
              <ISOAbbreviation>Clin Ther</ISOAbbreviation>
            </Journal>
            <ArticleTitle>The safety of <i>ondansetron</i> for nausea and vomiting.</ArticleTitle>
            <Abstract>
              <AbstractText>The safety of ondansetron has been evaluated in clinical trials.</AbstractText>
            </Abstract>
          </Article>
        </MedlineCitation>
      </PubmedArticle>
    </PubmedArticleSet>
    """

    article = PubMedClient()._parse_fetch_articles(xml)["1387251"]

    assert article.title == "The safety of ondansetron for nausea and vomiting."
    assert article.journal == "Clinical Therapeutics"
    assert article.year == "1992"
    assert article.abstract == "The safety of ondansetron has been evaluated in clinical trials."


def test_parse_fetch_articles_extracts_year_from_medline_date_fallback():
    xml = """
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <PMID>33075160</PMID>
          <Article>
            <Journal>
              <JournalIssue>
                <PubDate>
                  <MedlineDate>2020 Oct-Dec</MedlineDate>
                </PubDate>
              </JournalIssue>
              <ISOAbbreviation>Cochrane Database Syst Rev</ISOAbbreviation>
            </Journal>
            <ArticleTitle>Antiemetic drugs for prevention of postoperative nausea.</ArticleTitle>
          </Article>
        </MedlineCitation>
      </PubmedArticle>
    </PubmedArticleSet>
    """

    article = PubMedClient()._parse_fetch_articles(xml)["33075160"]

    assert article.journal == "Cochrane Database Syst Rev"
    assert article.year == "2020"
