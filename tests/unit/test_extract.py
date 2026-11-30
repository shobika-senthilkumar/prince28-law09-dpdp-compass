import pytest

from dpdpcompass.llm.doc_meta import DocMeta
from dpdpcompass.llm.extract import extract


def test_doc_meta_accepts_valid_metadata():
    meta = DocMeta(
        doc_kind="rule",
        year=2025,
        language="en",
        summary="Rules describing requirements for processing digital personal data.",
        topics=["Privacy", "Consent", "Data Protection"],
        instrument=["DPDP Rules 2025"],
        section_or_rule=["Rule 3"],
        duty=["Notice"],
        applies_to=["Data Fiduciary"],
        in_force_from=[],
        source_date=["2025-11-13"],
    )

    assert meta.doc_kind == "rule"
    assert meta.year == 2025
    assert meta.topics == ["privacy", "consent", "data protection"]


def test_doc_meta_rejects_unknown_fields():
    with pytest.raises(ValueError):
        DocMeta(
            doc_kind="rule",
            year=2025,
            language="en",
            summary="A valid summary containing enough characters.",
            topics=["privacy"],
            unknown_field="not allowed",
        )


def test_doc_meta_rejects_invalid_kind():
    with pytest.raises(ValueError):
        DocMeta(
            doc_kind="invalid_kind",
            year=2025,
            language="en",
            summary="A valid summary containing enough characters.",
            topics=["privacy"],
        )


def test_doc_meta_rejects_year_out_of_range():
    with pytest.raises(ValueError):
        DocMeta(
            doc_kind="rule",
            year=1940,
            language="en",
            summary="A valid summary containing enough characters.",
            topics=["privacy"],
        )


class FakeReply:
    def __init__(self, text: str):
        self.text = text


class FakeGateway:
    def __init__(self, text: str):
        self.text = text
        self.purpose = None
        self.response_format = None

    async def generate(
        self,
        prompt: str,
        *,
        purpose: str = "chat",
        response_format: dict | None = None,
    ):
        self.purpose = purpose
        self.response_format = response_format
        return FakeReply(self.text)


@pytest.mark.asyncio
async def test_extract_returns_doc_meta():
    gateway = FakeGateway(
        '{"doc_kind":"rule","year":2025,"language":"en",'
        '"summary":"Rules describing requirements for processing digital personal data.",'
        '"topics":["Privacy","Consent"],'
        '"instrument":["DPDP Rules 2025"],'
        '"section_or_rule":["Rule 3"],'
        '"duty":["Notice"],'
        '"applies_to":["Data Fiduciary"],'
        '"in_force_from":[],"source_date":["2025-11-13"]}'
    )

    result, repaired_count = await extract(
        "The Digital Personal Data Protection Rules 2025.",
        gateway,
    )

    assert result.doc_kind == "rule"
    assert result.year == 2025
    assert gateway.purpose == "extract"


@pytest.mark.asyncio
async def test_extract_rejects_invalid_json():
    gateway = FakeGateway("not valid json")

    with pytest.raises(ValueError, match="no JSON object"):
        await extract("Some document text.", gateway)


@pytest.mark.asyncio
async def test_extract_rejects_year_not_present_in_source():
    gateway = FakeGateway(
        '{"doc_kind":"rule","year":2025,"language":"en",'
        '"summary":"Rules describing requirements for processing digital personal data.",'
        '"topics":["privacy"],'
        '"instrument":["DPDP Rules"],'
        '"section_or_rule":[],"duty":[],"applies_to":[],"in_force_from":[],"source_date":[]}'
    )

    with pytest.raises(ValueError, match="year 2025 is not in the document"):
        await extract(
            "The document discusses digital personal data protection rules.",
            gateway,
        )
