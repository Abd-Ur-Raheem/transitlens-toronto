"""Create six synthetic records for an isolated GitHub Actions runner only."""
import hashlib
import json
import os
from pathlib import Path


def main():
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise SystemExit("CI-only fixture; do not run in a local project.")
    root = Path("data")
    if root.exists():
        raise SystemExit("Existing data directory; refusing to create fixtures.")
    for mode in ("subway", "bus", "streetcar"):
        run_id = "20250102T000000_ci_fixture"
        destination = root / "raw" / mode / run_id
        destination.mkdir(parents=True)
        date = "2025-01-01T00:00:00" if mode == "bus" else "2025-01-01"
        rows = [
            {
                "_id": i, "Date": date, "Time": "08:00", "Day": "Wednesday",
                "Line": "CI ROUTE", "Station": "CI STATION", "Code": "CI",
                "Bound": "N", "Vehicle": "1", "Min Delay": str(delay),
                "Min Gap": "25",
            }
            for i, delay in [(1, 0), (2, 25)]
        ]
        payload = "".join(json.dumps(row) + "\n" for row in rows).encode()
        (destination / "records.ndjson").write_bytes(payload)
        manifest = {
            "mode": mode, "run_id": run_id, "sample": False,
            "source_resource": "ci-synthetic-fixture",
            "source_total": 2, "row_count": 2,
            "completed_utc": "2025-01-02T00:00:00+00:00",
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        (destination / "manifest.json").write_text(json.dumps(manifest))
    print("Created 6 synthetic records; no live API calls.")


if __name__ == "__main__":
    main()
