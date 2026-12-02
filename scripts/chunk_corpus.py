import argparse
import time

from dpdpcompass.config import Settings
from dpdpcompass.db.chunks import ChunkRepository
from dpdpcompass.db.session import SessionLocal
from dpdpcompass.ingest.chunk import chunk_pages


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--strategy",
        choices=("structure", "fixed"),
        default="structure",
    )
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()

    settings = Settings()
    started = time.perf_counter()
    processed = 0
    chunks = 0

    with SessionLocal() as session:
        repository = ChunkRepository(session)
        documents = repository.todo(
            args.strategy,
            rebuild=args.rebuild,
        )

        for document in documents:
            pages = repository.pages(document.id)
            pieces = chunk_pages(
                pages,
                strategy=args.strategy,
                max_tokens=settings.chunk_tokens,
                overlap=settings.chunk_overlap,
            )

            count = repository.replace(
                document,
                args.strategy,
                pieces,
            )

            processed += 1
            chunks += count

    elapsed = time.perf_counter() - started

    print(f"{args.strategy}: {processed} document(s) -> {chunks} chunk(s) in {elapsed:.1f} s")


if __name__ == "__main__":
    main()
