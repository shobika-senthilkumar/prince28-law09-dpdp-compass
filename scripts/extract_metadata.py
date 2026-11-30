from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import select

from dpdpcompass.db.models import Document, Page
from dpdpcompass.db.session import SessionLocal
from dpdpcompass.llm.doc_meta import DocMeta
from dpdpcompass.llm.extract import extract
from dpdpcompass.llm.ollama import OllamaProvider


class OllamaGateway:
    def __init__(self) -> None:
        self.provider = OllamaProvider(
            model="llama3.2:3b",
            base_url="http://localhost:11434/v1",
            timeout=120,
        )

    async def generate(
        self,
        prompt: str,
        *,
        purpose: str = "extract",
        response_format: dict | None = None,
    ):
        return await self.provider.generate(
            prompt,
            response_format=response_format,
        )


async def main(
    limit: int,
    retry_failed: bool,
    use_schema: bool,
    document_id: int | None,
) -> None:
    gateway = OllamaGateway()

    schema = None
    if use_schema:
        schema = {
            "type": "json_schema",
            "json_schema": {
                "name": "doc_meta",
                "strict": True,
                "schema": DocMeta.model_json_schema(),
            },
        }

    # Load document IDs first, then close the database session.
    with SessionLocal() as session:
        query = (
            select(Document)
            .join(Page, Page.doc_id == Document.id)
            .distinct()
            .order_by(Document.id)
            .limit(limit)
        )

        if document_id is not None:
            query = query.where(Document.id == document_id)

        documents = list(session.scalars(query))

        document_data: list[tuple[int, str]] = []

        for document in documents:
            if document.metadata_source == "llm:extract_v1" and not retry_failed:
                print(f"SKIP document={document.id} already has metadata")
                continue

            pages = list(
                session.scalars(
                    select(Page).where(Page.doc_id == document.id).order_by(Page.page_no)
                )
            )

            if not pages:
                print(f"SKIP document={document.id} no parsed pages")
                continue

            text = "\n\n".join(page.text or "" for page in pages)

            if not text.strip():
                print(f"SKIP document={document.id} empty text")
                continue

            document_data.append((document.id, text))

    # The database session is now closed while Ollama is running.
    for current_document_id, text in document_data:
        try:
            if use_schema:
                metadata, repaired_count = await extract(
                    text,
                    gateway,
                    response_format=schema,
                )
            else:
                metadata, repaired_count = await extract(
                    text,
                    gateway,
                )

            # Open a fresh short-lived transaction only for the UPDATE.
            with SessionLocal() as session:
                document = session.scalar(
                    select(Document).where(Document.id == current_document_id)
                )

                if document is None:
                    print(f"FAIL document={current_document_id} Document not found")
                    continue

                document.document_metadata = metadata.model_dump(mode="json")
                document.metadata_source = "llm:extract_v1"

                session.commit()

            print(
                f"OK document={current_document_id} "
                f"kind={metadata.doc_kind} "
                f"year={metadata.year} "
                f"repaired_chunks={repaired_count}"
            )

        except Exception as exc:
            print(f"FAIL document={current_document_id} {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--schema", action="store_true")
    parser.add_argument("--document-id", type=int, default=None)

    args = parser.parse_args()

    asyncio.run(
        main(
            limit=args.limit,
            retry_failed=args.retry_failed,
            use_schema=args.schema,
            document_id=args.document_id,
        )
    )
