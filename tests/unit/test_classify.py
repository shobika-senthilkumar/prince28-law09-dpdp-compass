import pytest

from dpdpcompass.llm.classify import classify
from dpdpcompass.llm.gateway import LLMGateway
from dpdpcompass.llm.types import Reply


class FakeLLM:
    def __init__(self, response: str):
        self.name = "fake"
        self.model = "test-model"
        self.response = response
        self.calls = 0
        self.prompts: list[str] = []

    async def generate(self, prompt: str) -> Reply:
        self.calls += 1
        self.prompts.append(prompt)
        return Reply(
            text=self.response,
            provider=self.name,
            model=self.model,
            tokens_in=10,
            tokens_out=2,
        )

    async def stream(self, prompt: str):
        yield self.response


@pytest.fixture
def no_record(monkeypatch):
    monkeypatch.setattr(
        "dpdpcompass.llm.gateway.record_call",
        lambda **kwargs: None,
    )


@pytest.mark.asyncio
async def test_classify_docs(no_record):
    llm = FakeLLM("docs")
    gateway = LLMGateway([llm])

    result = await classify(
        "What rights does a Data Principal have?",
        gateway,
    )

    assert result == "docs"
    assert llm.calls == 1


@pytest.mark.asyncio
async def test_classify_personal(no_record):
    llm = FakeLLM("personal")
    gateway = LLMGateway([llm])

    result = await classify(
        "How can I improve my public speaking?",
        gateway,
    )

    assert result == "personal"


@pytest.mark.asyncio
async def test_classify_off_topic(no_record):
    llm = FakeLLM("off_topic")
    gateway = LLMGateway([llm])

    result = await classify(
        "Explain how photosynthesis works.",
        gateway,
    )

    assert result == "off_topic"


@pytest.mark.asyncio
async def test_classify_strips_markdown(no_record):
    llm = FakeLLM("`docs`")
    gateway = LLMGateway([llm])

    result = await classify("What is the DPDP Act?", gateway)

    assert result == "docs"


@pytest.mark.asyncio
async def test_classify_rejects_invalid_label(no_record):
    llm = FakeLLM("maybe")
    gateway = LLMGateway([llm])

    with pytest.raises(ValueError, match="Invalid classifier label"):
        await classify("What is this?", gateway)


@pytest.mark.asyncio
async def test_classify_rejects_empty_question(no_record):
    llm = FakeLLM("docs")
    gateway = LLMGateway([llm])

    with pytest.raises(ValueError, match="question must not be empty"):
        await classify("   ", gateway)

    assert llm.calls == 0


@pytest.mark.asyncio
async def test_classify_uses_requested_prompt_version(no_record):
    llm = FakeLLM("docs")
    gateway = LLMGateway([llm])

    await classify(
        "What is the DPDP Act?",
        gateway,
        version="v1",
    )

    assert "Classify the user's question." in llm.prompts[0]
