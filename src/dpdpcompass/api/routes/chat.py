from collections import defaultdict, deque
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from dpdpcompass.api.deps import get_llm_gateway
from dpdpcompass.llm.classify import classify
from dpdpcompass.llm.db.llm_calls import daily_usage
from dpdpcompass.llm.gateway import LLMGateway

router = APIRouter(prefix="/v1", tags=["chat"])

PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "chat_system_v1.md"
MAX_MEMORY_MESSAGES = 6

PERSONAL_RESPONSE = "I can't know that."
OFF_TOPIC_RESPONSE = "I can only help with DPDP-related questions."

conversation_memory: dict[str, deque[dict[str, str]]] = defaultdict(
    lambda: deque(maxlen=MAX_MEMORY_MESSAGES)
)


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


def load_system_prompt() -> str:
    """Load the versioned system prompt for chat."""
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def get_gateway() -> LLMGateway:
    """Provide the configured LLM gateway."""
    return get_llm_gateway()


GATEWAY_DEP = Depends(get_gateway)


def build_prompt(conversation_id: str, message: str) -> str:
    """Build a prompt using the latest six messages for the conversation."""
    system_prompt = load_system_prompt()
    history = conversation_memory[conversation_id]

    history_text = "\n".join(f"{item['role']}: {item['content']}" for item in history)

    if history_text:
        return (
            f"{system_prompt}\n\nConversation history:\n{history_text}\n\nUser question: {message}"
        )

    return f"{system_prompt}\n\nUser question: {message}"


async def stream_with_memory(
    gateway: LLMGateway,
    prompt: str,
    conversation_id: str,
    message: str,
) -> AsyncIterator[str]:
    """Stream the response and save the completed user/assistant exchange."""
    response_chunks: list[str] = []

    async for chunk in gateway.stream(prompt):
        response_chunks.append(chunk)
        yield chunk

    conversation_memory[conversation_id].append({"role": "user", "content": message})
    conversation_memory[conversation_id].append(
        {"role": "assistant", "content": "".join(response_chunks)}
    )


@router.post("/chat")
async def chat(
    request: ChatRequest,
    gateway: LLMGateway = GATEWAY_DEP,
) -> StreamingResponse:
    """Classify the question before deciding whether to call the LLM."""

    conversation_id = request.conversation_id or uuid4().hex

    label = await classify(
        request.message,
        gateway,
        version="v4",
    )

    if label == "personal":
        return StreamingResponse(
            iter([PERSONAL_RESPONSE]),
            media_type="text/plain",
            headers={"X-Conversation-ID": conversation_id},
        )

    if label == "off_topic":
        return StreamingResponse(
            iter([OFF_TOPIC_RESPONSE]),
            media_type="text/plain",
            headers={"X-Conversation-ID": conversation_id},
        )

    prompt = build_prompt(conversation_id, request.message)

    return StreamingResponse(
        stream_with_memory(
            gateway,
            prompt,
            conversation_id,
            request.message,
        ),
        media_type="text/plain",
        headers={"X-Conversation-ID": conversation_id},
    )


@router.get("/usage")
async def usage() -> dict:
    """Return today's LLM usage."""
    return daily_usage(date.today())
