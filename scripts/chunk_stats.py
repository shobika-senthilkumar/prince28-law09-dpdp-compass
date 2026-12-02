from dpdpcompass.config import Settings
from dpdpcompass.db.chunks import ChunkRepository
from dpdpcompass.db.session import SessionLocal


def main() -> None:
    settings = Settings()

    with SessionLocal() as session:
        repository = ChunkRepository(session)

        for strategy in ("structure", "fixed"):
            stats = repository.stats(
                strategy=strategy,
                limit_tokens=settings.chunk_tokens,
            )
            print(f"\n{strategy}")
            for key, value in stats.items():
                print(f"{key}: {value}")


if __name__ == "__main__":
    main()
