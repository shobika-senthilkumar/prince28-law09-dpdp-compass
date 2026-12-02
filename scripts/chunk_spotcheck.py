from dpdpcompass.db.chunks import ChunkRepository
from dpdpcompass.db.session import SessionLocal


def main() -> None:
    with SessionLocal() as session:
        repository = ChunkRepository(session)

        for strategy in ("structure", "fixed"):
            print(f"\n{'=' * 20} {strategy.upper()} {'=' * 20}")
            samples = repository.sample(strategy, count=5, seed=42)

            for index, sample in enumerate(samples, start=1):
                print(f"\n--- Sample {index} ---")
                print(f"ID: {sample['id']}")
                print(f"Document: {sample['document']}")
                print(f"Page: {sample['page']}")
                print(f"Headings: {sample['headings']}")
                print(f"Kind: {sample['kind']}")
                print(f"Tokens: {sample['tokens']}")
                print(f"Text: {sample['text'][:500]}")


if __name__ == "__main__":
    main()
