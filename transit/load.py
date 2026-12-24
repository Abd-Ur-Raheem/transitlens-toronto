import argparse
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

MODES = ("subway", "bus", "streetcar")


def latest_snapshot(mode, sample):
    folder = "samples" if sample else "raw"
    root = Path("data") / folder / mode

    snapshots = sorted(root.glob("*/manifest.json"))

    if not snapshots:
        raise FileNotFoundError(
            f"No completed snapshot found for {mode} in {root}"
        )

    return snapshots[-1]


def load_snapshot(conn, manifest_path, sample):
    manifest = json.loads(manifest_path.read_text())
    mode = manifest["mode"]
    run_id = manifest["run_id"]

    records_path = manifest_path.parent / "records.ndjson"

    if manifest["sample"] != sample:
        raise ValueError("Incorrect snapshot type")

    if not sample and manifest["row_count"] != manifest["source_total"]:
        raise ValueError("Incomplete full snapshot")

    with conn.transaction():
        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO raw.ingestion_runs
                (mode, run_id, source_resource, source_total,
                 row_count, is_sample, completed_at, sha256, manifest)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (mode, run_id) DO NOTHING
                RETURNING run_id
            """, (
                mode,
                run_id,
                manifest["source_resource"],
                manifest["source_total"],
                manifest["row_count"],
                manifest["sample"],
                manifest["completed_utc"],
                manifest["sha256"],
                Jsonb(manifest)
            ))

            if cur.fetchone() is None:
                cur.execute("""
                    SELECT sha256, row_count
                    FROM raw.ingestion_runs
                    WHERE mode = %s AND run_id = %s
                """, (mode, run_id))

                existing = cur.fetchone()

                cur.execute("""
                    SELECT COUNT(*)
                    FROM raw.delay_records
                    WHERE mode = %s AND run_id = %s
                """, (mode, run_id))

                actual_count = cur.fetchone()[0]

                if existing != (
                    manifest["sha256"], manifest["row_count"]
                ) or actual_count != manifest["row_count"]:
                    raise ValueError("Existing snapshot is inconsistent")

                print(f"{mode}: already loaded, skipping")
                return

            count = 0
            digest = hashlib.sha256()

            with cur.copy("""
                COPY raw.delay_records
                (mode, run_id, source_id, payload)
                FROM STDIN
            """) as copy:

                with records_path.open("rb") as file:
                    for line in file:
                        digest.update(line)
                        record = json.loads(line)

                        copy.write_row((
                            mode,
                            run_id,
                            record["_id"],
                            Jsonb(record)
                        ))

                        count += 1

            if count != manifest["row_count"]:
                raise ValueError("Row count mismatch")

            if digest.hexdigest() != manifest["sha256"]:
                raise ValueError("Checksum mismatch")

    print(f"{mode}: successfully loaded {count:,} records")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()

    load_dotenv(".env")

    snapshots = [
        latest_snapshot(mode, args.sample)
        for mode in MODES
    ]

    with psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=int(os.getenv("PGPORT", "5433")),
        dbname="transit",
        user="transit",
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=True
    ) as conn:

        for snapshot in snapshots:
            load_snapshot(conn, snapshot, args.sample)


if __name__ == "__main__":
    main()
