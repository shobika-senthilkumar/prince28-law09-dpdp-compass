import argparse
import time

import httpx


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()

    headers = {}
    token = "dev-admin-token"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    with httpx.Client(base_url=args.url, headers=headers, timeout=10.0) as client:
        payload = {"limit": args.limit, "retry_failed": args.retry_failed}
        response = client.post("/v1/ingest", json=payload)
        print(f"HTTP {response.status_code}: {response.text}")

        if response.status_code not in {200, 202}:
            raise SystemExit(1)

        data = response.json()
        job_id = data.get("job_id")
        if job_id is None:
            return

        while True:
            progress = client.get(f"/v1/ingest/{job_id}").json()
            print(
                f"working queued={progress['queued']} "
                f"running={progress['running']} "
                f"done={progress['done']} "
                f"skipped={progress['skipped']} "
                f"failed={progress['failed']}"
            )

            if progress["queued"] == 0 and progress["running"] == 0:
                print("finished")
                break

            time.sleep(2)


if __name__ == "__main__":
    main()
