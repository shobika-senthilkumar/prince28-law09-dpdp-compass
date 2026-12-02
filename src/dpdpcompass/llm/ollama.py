import json
import time
from collections.abc import AsyncIterator

import httpx

from .types import LLMError, Reply


class OllamaProvider:
    """Ollama provider using its local OpenAI-compatible endpoint."""

    name = "ollama"

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434/v1",
        timeout: float = 120.0,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def generate(
        self,
        prompt: str,
        *,
        response_format: dict | None = None,
    ) -> Reply:
        started = time.perf_counter()

        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt},
            ],
        }

        if response_format is not None:
            payload["response_format"] = response_format

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()

        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc

        data = response.json()
        choice = data["choices"][0]
        usage = data.get("usage", {})

        return Reply(
            text=choice["message"]["content"],
            provider=self.name,
            model=self.model,
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    async def stream(self, prompt: str) -> AsyncIterator[str]:
        """Stream response text chunks from Ollama."""
        try:
            async with (
                httpx.AsyncClient(timeout=self.timeout) as client,
                client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "messages": [
                            {"role": "user", "content": prompt},
                        ],
                        "stream": True,
                    },
                ) as response,
            ):
                if response.status_code != 200:
                    await response.aread()
                    raise LLMError(f"Ollama request failed: HTTP {response.status_code}")

                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue

                    payload = line[5:].strip()

                    if payload == "[DONE]":
                        return

                    try:
                        data = json.loads(payload)
                    except json.JSONDecodeError:
                        continue

                    for choice in data.get("choices", []):
                        piece = choice.get("delta", {}).get("content") or ""
                        if piece:
                            yield piece

        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama stream failed: {exc}") from exc
