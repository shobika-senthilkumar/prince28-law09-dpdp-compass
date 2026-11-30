from collections.abc import AsyncIterator
from types import SimpleNamespace

from fastapi.testclient import TestClient

from dpdpcompass.api.main import app
from dpdpcompass.api.routes.chat import conversation_memory, get_gateway


class StreamingFakeGateway:
    async def generate(
        self,
        prompt: str,
        *,
        purpose: str = "classify",
    ):
        return SimpleNamespace(text="docs")

    async def stream(
        self,
        prompt: str,
        *,
        purpose: str = "chat",
    ) -> AsyncIterator[str]:
        yield "Hello "
        yield "from DPDP Compass."


class PromptFakeGateway:
    def __init__(self) -> None:
        self.prompt = ""

    async def generate(
        self,
        prompt: str,
        *,
        purpose: str = "classify",
    ):
        return SimpleNamespace(text="docs")

    async def stream(
        self,
        prompt: str,
        *,
        purpose: str = "chat",
    ) -> AsyncIterator[str]:
        self.prompt = prompt
        yield "OK"


class MemoryFakeGateway:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def generate(
        self,
        prompt: str,
        *,
        purpose: str = "classify",
    ):
        return SimpleNamespace(text="docs")

    async def stream(
        self,
        prompt: str,
        *,
        purpose: str = "chat",
    ) -> AsyncIterator[str]:
        self.prompts.append(prompt)
        yield "Assistant reply"


class RoutingFakeGateway:
    def __init__(self, label: str) -> None:
        self.label = label
        self.generate_calls = 0
        self.stream_calls = 0

    async def generate(
        self,
        prompt: str,
        *,
        purpose: str = "classify",
    ):
        self.generate_calls += 1
        return SimpleNamespace(text=self.label)

    async def stream(
        self,
        prompt: str,
        *,
        purpose: str = "chat",
    ) -> AsyncIterator[str]:
        self.stream_calls += 1
        yield "LLM response"


def test_chat_route_streams_response():
    app.dependency_overrides[get_gateway] = lambda: StreamingFakeGateway()

    try:
        client = TestClient(app)

        response = client.post(
            "/v1/chat",
            json={"message": "What is the DPDP Act?"},
        )

        assert response.status_code == 200
        assert response.text == "Hello from DPDP Compass."
        assert response.headers["X-Conversation-ID"]
    finally:
        app.dependency_overrides.clear()


def test_chat_includes_system_prompt():
    gateway = PromptFakeGateway()
    app.dependency_overrides[get_gateway] = lambda: gateway

    try:
        client = TestClient(app)

        response = client.post(
            "/v1/chat",
            json={"message": "What is DPDP?"},
        )

        assert response.status_code == 200
        assert "You are the assistant inside DPDP Compass." in gateway.prompt
        assert "What is DPDP?" in gateway.prompt
    finally:
        app.dependency_overrides.clear()


def test_chat_memory_keeps_previous_messages():
    gateway = MemoryFakeGateway()
    app.dependency_overrides[get_gateway] = lambda: gateway

    conversation_id = "memory-test"

    try:
        client = TestClient(app)

        first_response = client.post(
            "/v1/chat",
            json={
                "message": "What is the DPDP Act?",
                "conversation_id": conversation_id,
            },
        )

        assert first_response.status_code == 200

        second_response = client.post(
            "/v1/chat",
            json={
                "message": "What did I just ask you?",
                "conversation_id": conversation_id,
            },
        )

        assert second_response.status_code == 200

        second_prompt = gateway.prompts[-1]

        assert "What is the DPDP Act?" in second_prompt
        assert "What did I just ask you?" in second_prompt
        assert "Assistant reply" in second_prompt
    finally:
        conversation_memory.pop(conversation_id, None)
        app.dependency_overrides.clear()


def test_chat_memory_is_limited_to_six_messages():
    gateway = MemoryFakeGateway()
    app.dependency_overrides[get_gateway] = lambda: gateway

    conversation_id = "limit-test"

    try:
        client = TestClient(app)

        for index in range(4):
            response = client.post(
                "/v1/chat",
                json={
                    "message": f"Question {index}",
                    "conversation_id": conversation_id,
                },
            )

            assert response.status_code == 200

        memory = conversation_memory[conversation_id]

        assert len(memory) == 6
        assert memory[0]["content"] == "Question 1"
        assert memory[-1]["content"] == "Assistant reply"
    finally:
        conversation_memory.pop(conversation_id, None)
        app.dependency_overrides.clear()


def test_chat_personal_question_does_not_call_second_llm():
    gateway = RoutingFakeGateway("personal")
    app.dependency_overrides[get_gateway] = lambda: gateway

    try:
        client = TestClient(app)

        response = client.post(
            "/v1/chat",
            json={"message": "What programming language should I learn?"},
        )

        assert response.status_code == 200
        assert response.text == "I can't know that."
        assert gateway.generate_calls == 1
        assert gateway.stream_calls == 0
    finally:
        app.dependency_overrides.clear()


def test_chat_off_topic_question_does_not_call_second_llm():
    gateway = RoutingFakeGateway("off_topic")
    app.dependency_overrides[get_gateway] = lambda: gateway

    try:
        client = TestClient(app)

        response = client.post(
            "/v1/chat",
            json={"message": "What is the best movie this weekend?"},
        )

        assert response.status_code == 200
        assert response.text == "I can only help with DPDP-related questions."
        assert gateway.generate_calls == 1
        assert gateway.stream_calls == 0
    finally:
        app.dependency_overrides.clear()


def test_llm_status():
    from dpdpcompass.api.deps import get_llm_gateway
    from dpdpcompass.llm.gateway import LLMGateway

    gateway = LLMGateway(
        [
            type("FakeProvider", (), {"name": "gemini", "model": "test-gemini"})(),
            type("FakeProvider", (), {"name": "groq", "model": "test-groq"})(),
        ]
    )

    app.dependency_overrides[get_llm_gateway] = lambda: gateway

    try:
        client = TestClient(app)
        response = client.get("/v1/llm/status")

        assert response.status_code == 200
        data = response.json()

        assert data["providers"][0]["provider"] == "gemini"
        assert data["providers"][0]["model"] == "test-gemini"
        assert data["providers"][0]["circuit"] == "closed"

        assert data["providers"][1]["provider"] == "groq"
        assert data["providers"][1]["model"] == "test-groq"
        assert data["providers"][1]["circuit"] == "closed"
    finally:
        app.dependency_overrides.clear()
