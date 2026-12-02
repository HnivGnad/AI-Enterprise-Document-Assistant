from unittest.mock import Mock
from uuid import uuid4

from app.schemas.search import SearchHit, SourceLocator
from app.schemas.summarize import SummaryRequest
from app.services.summarize import SummaryService


def test_summary_abstains_on_mixed_valid_and_unsupported_ids():
    hit = SearchHit(
        document_id=uuid4(),
        chunk_id=uuid4(),
        filename="policy.txt",
        excerpt="Expiring reservations require written approval.",
        locator=SourceLocator(reference="paragraph:1"),
        rank=1,
        score=0,
        method="semantic",
    )
    search = Mock()
    search.document_evidence.return_value = [hit]
    generator = Mock()
    generator.generate.return_value = "S1,S99"
    result = SummaryService(search, generator).summarize(
        SummaryRequest(document_id=hit.document_id)
    )

    assert result.abstained and result.citations == []
    search.confirm_source.assert_not_called()
