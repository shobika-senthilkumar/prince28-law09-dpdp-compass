import asyncio
import hashlib
import json
from pathlib import Path

from dpdpcompass.api.deps import get_llm_gateway
from dpdpcompass.llm.classify import classify

ROOT = Path(__file__).resolve().parents[1]
TESTSET = ROOT / "eval" / "prompt_testset.jsonl"
PROMPTS = ROOT / "prompts"
CACHE = ROOT / "eval" / "cache"


def load_testset() -> list[dict]:
    rows = []

    for line in TESTSET.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            rows.append(json.loads(line))

    return rows


def cache_key(version: str, question: str) -> str:
    prompt = (PROMPTS / f"classify_{version}.md").read_text(encoding="utf-8-sig")

    value = f"{version}\n{prompt}\n{question}"

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def cache_path(version: str, question: str) -> Path:
    return CACHE / f"{cache_key(version, question)}.json"


async def evaluate_version(
    gateway,
    version: str,
    rows: list[dict],
) -> tuple[int, int]:
    correct = 0
    total = len(rows)

    for index, row in enumerate(rows, start=1):
        question = row["question"]
        expected = row["label"]

        path = cache_path(version, question)

        if path.exists():
            result = json.loads(path.read_text(encoding="utf-8"))
            predicted = result["label"]
            source = "cache"
        else:
            predicted = await classify(
                question,
                gateway,
                version=version,
            )

            path.write_text(
                json.dumps(
                    {
                        "version": version,
                        "question": question,
                        "expected": expected,
                        "label": predicted,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            source = "model"

        if predicted == expected:
            correct += 1

        print(f"{version} [{index:02}/{total}] {expected:10} -> {predicted:10} ({source})")

    return correct, total


async def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)

    rows = load_testset()

    print(f"Loaded {len(rows)} test questions.")
    print("Using the application's configured LLM gateway.")
    print()

    gateway = get_llm_gateway()

    for version in ("v1", "v2", "v3", "v4"):
        correct, total = await evaluate_version(
            gateway,
            version,
            rows,
        )

        accuracy = correct / total * 100

        print(f"\n{version}: {correct}/{total} = {accuracy:.1f}%\n")


if __name__ == "__main__":
    asyncio.run(main())
