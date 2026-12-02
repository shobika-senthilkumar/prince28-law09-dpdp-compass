from pathlib import Path

from sqlalchemy import select

from dpdpcompass.db.models import Document, Page
from dpdpcompass.db.session import SessionLocal
from dpdpcompass.ingest.parse import parse_file

with SessionLocal() as session:
    documents = session.scalars(select(Document).where(Document.document_type != "record")).all()

    updated = 0

    for document in documents:
        raw_files = list(Path("data/raw").rglob(f"{document.title}.pdf"))

        if not raw_files:
            print(f"SKIP: no PDF found for {document.title}")
            continue

        parsed = parse_file(raw_files[0])

        pages = session.scalars(
            select(Page).where(Page.doc_id == document.id).order_by(Page.page_no)
        ).all()

        for db_page, parsed_page in zip(pages, parsed.pages, strict=False):
            db_page.headings = parsed_page.headings

        updated += len(pages)
        print(f"UPDATED: {document.title} -> {len(pages)} page(s)")

    session.commit()
    print(f"\nUpdated {updated} page(s).")
