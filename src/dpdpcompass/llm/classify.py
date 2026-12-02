from pathlib import Path

from dpdpcompass.llm.gateway import LLMGateway

VALID_LABELS = {"docs", "personal", "off_topic"}


def _load_prompt(version: str) -> str:
    prompt_path = Path(__file__).resolve().parents[3] / "prompts" / f"classify_{version}.md"
    return prompt_path.read_text(encoding="utf-8")


async def classify(
    question: str,
    gateway: LLMGateway,
    *,
    version: str = "v3",
) -> str:
    """Classify a user question into docs, personal, or off_topic."""

    if not question.strip():
        raise ValueError("question must not be empty")

    prompt = f"{_load_prompt(version)}\n\nUser question:\n{question.strip()}\n\nLabel:"

    reply = await gateway.generate(prompt, purpose="classify")
    label = reply.text.strip().lower()

    # Handle accidental Markdown/code formatting from a model.
    label = label.strip("`").strip()

    if label not in VALID_LABELS:
        raise ValueError(f"Invalid classifier label: {label!r}")

    return label
