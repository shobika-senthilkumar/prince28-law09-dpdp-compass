from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from dpdpcompass.llm.doc_meta import DocMeta

CHUNK_SIZE = 3_000


def _load_prompt() -> str:
    return Path("prompts/extract_v1.md").read_text(encoding="utf-8")


def _schema() -> dict:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "doc_meta",
            "strict": True,
            "schema": DocMeta.model_json_schema(),
        },
    }


def _normalize_data(data: dict) -> tuple[dict, bool]:
    repaired = False

    list_fields = [
        "topics",
        "instrument",
        "section_or_rule",
        "duty",
        "applies_to",
        "in_force_from",
        "source_date",
    ]

    for field in list_fields:
        value = data.get(field)

        if value is None:
            data[field] = []
            repaired = True
        elif isinstance(value, str):
            data[field] = [value] if value.strip() else []
            repaired = True
        elif not isinstance(value, list):
            data[field] = [str(value)]
            repaired = True

        cleaned = [str(item).strip() for item in data[field] if str(item).strip()]

        max_items = 6 if field == "topics" else 8
        if len(cleaned) > max_items:
            cleaned = cleaned[:max_items]
            repaired = True

        if cleaned != data[field]:
            data[field] = cleaned
            repaired = True

    if isinstance(data.get("topics"), list):
        lowered = [topic.lower() for topic in data["topics"]]
        unique = list(dict.fromkeys(lowered))

        if unique != data["topics"]:
            data["topics"] = unique
            repaired = True

    year = data.get("year")

    if year is not None:
        try:
            year = int(year)
        except (TypeError, ValueError):
            data["year"] = None
            repaired = True
        else:
            if year < 1950 or year > 2027:
                data["year"] = None
                repaired = True

    summary = data.get("summary")

    if isinstance(summary, str):
        cleaned_summary = summary.strip()

        if len(cleaned_summary) > 300:
            data["summary"] = cleaned_summary[:300].rstrip()
            repaired = True
        elif cleaned_summary != summary:
            data["summary"] = cleaned_summary
            repaired = True

    return data, repaired


def _parse_reply(raw: str) -> tuple[DocMeta, bool]:
    repaired = False
    raw = raw.strip()

    if "```" in raw:
        lines = raw.splitlines()
        cleaned_lines = [line for line in lines if not line.strip().startswith("```")]
        cleaned = "\n".join(cleaned_lines).strip()

        if cleaned != raw:
            raw = cleaned
            repaired = True

    start = raw.find("{")
    end = raw.rfind("}")

    if start >= 0 and end > start:
        extracted = raw[start : end + 1]

        if extracted != raw:
            raw = extracted
            repaired = True
    else:
        raise ValueError(f"LLM returned no JSON object. Raw response: {raw[:200]!r}")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM returned invalid JSON: {exc}. Raw response: {raw[:300]!r}") from exc

    if not isinstance(data, dict):
        raise ValueError("LLM returned JSON that is not an object")

    data, normalized = _normalize_data(data)
    repaired = repaired or normalized

    try:
        return DocMeta.model_validate(data), repaired
    except ValidationError as exc:
        raise ValueError(f"Invalid DocMeta: {exc}") from exc


def _merge_metadata(items: list[DocMeta]) -> DocMeta:
    if not items:
        raise ValueError("No metadata chunks to merge")

    first = items[0]

    topics: list[str] = []
    instrument: list[str] = []
    section_or_rule: list[str] = []
    duty: list[str] = []
    applies_to: list[str] = []
    in_force_from: list[str] = []
    source_date: list[str] = []

    def add_unique(target: list[str], values: list[str]) -> None:
        for value in values:
            value = value.strip()
            if value and value not in target and len(target) < 8:
                target.append(value)

    for item in items:
        add_unique(topics, item.topics)
        add_unique(instrument, item.instrument)
        add_unique(section_or_rule, item.section_or_rule)
        add_unique(duty, item.duty)
        add_unique(applies_to, item.applies_to)
        add_unique(in_force_from, item.in_force_from)
        add_unique(source_date, item.source_date)

    doc_kind = first.doc_kind
    language = first.language
    year = first.year
    summary = first.summary

    for item in items:
        if doc_kind == "other" and item.doc_kind != "other":
            doc_kind = item.doc_kind

        if language == "other" and item.language != "other":
            language = item.language

        if year is None and item.year is not None:
            year = item.year

        if len(item.summary) > len(summary):
            summary = item.summary

    return DocMeta(
        doc_kind=doc_kind,
        year=year,
        language=language,
        summary=summary[:300],
        topics=topics[:6],
        instrument=instrument[:8],
        section_or_rule=section_or_rule[:8],
        duty=duty[:8],
        applies_to=applies_to[:8],
        in_force_from=in_force_from[:8],
        source_date=source_date[:8],
    )


async def extract(text: str, gateway, response_format: dict | None = None):
    if not text.strip():
        raise ValueError("Document text is empty")

    prompt = _load_prompt()

    chunks = [text[index : index + CHUNK_SIZE] for index in range(0, len(text), CHUNK_SIZE)]

    metadata_items: list[DocMeta] = []
    repaired_count = 0

    for index, chunk in enumerate(chunks, start=1):
        chunk_prompt = (
            prompt
            + "\n\n"
            + "Extract metadata from ONLY this document chunk.\n"
            + f"Chunk {index} of {len(chunks)}.\n"
            + "\nDOCUMENT CHUNK:\n"
            + chunk
        )

        reply = await gateway.generate(
            chunk_prompt,
            purpose="extract",
            response_format=response_format,
        )

        try:
            metadata, repaired = _parse_reply(reply.text)

        except ValueError as first_error:
            retry_prompt = (
                prompt
                + "\n\n"
                + "Return ONLY one valid JSON object matching the schema.\n"
                + "Do not include Markdown or explanations.\n"
                + f"Chunk {index} of {len(chunks)}.\n"
                + "\nDOCUMENT CHUNK:\n"
                + chunk
            )

            retry_reply = await gateway.generate(
                retry_prompt,
                purpose="extract",
                response_format=response_format,
            )

            try:
                metadata, repaired = _parse_reply(retry_reply.text)
                repaired = True

            except ValueError as retry_error:
                raise ValueError(
                    f"Chunk {index}/{len(chunks)} failed after retry. "
                    f"First error: {first_error}. "
                    f"Retry error: {retry_error}"
                ) from retry_error

        if metadata.year is not None and str(metadata.year) not in text:
            raise ValueError(f"year {metadata.year} is not in the document")

        metadata_items.append(metadata)

        if repaired:
            repaired_count += 1

    return _merge_metadata(metadata_items), repaired_count
