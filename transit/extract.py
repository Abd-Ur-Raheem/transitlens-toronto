"""Extract TTC delay data to immutable, auditable NDJSON snapshots."""
import argparse
import hashlib
import json
import logging
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

BASE_URL = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action"
MODES = ("subway", "bus", "streetcar")
LOG = logging.getLogger(__name__)


def ckan(action, **params):
    """Call a CKAN endpoint with bounded retry for transient errors."""
    url = f"{BASE_URL}/{action}?{urlencode(params)}"
    for attempt in range(4):
        try:
            req = Request(url, headers={"User-Agent": "toronto-transit-analytics/0.1"})
            with urlopen(req, timeout=60) as response:
                payload = json.load(response)
            if not payload.get("success"):
                raise RuntimeError(f"CKAN rejected {action}: {payload.get('error')}")
            return payload["result"]
        except HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (URLError, TimeoutError):
            if attempt == 3:
                raise
        LOG.warning("Retrying %s (attempt %s)", action, attempt + 2)
        time.sleep(2 ** attempt)


def discover(mode, api=ckan):
    """Select the official active 2025+ table, not its duplicate export formats."""
    package = api("package_show", id=f"ttc-{mode}-delay-data")
    expected = f"ttc {mode} delay data since 2025"
    matches = [
        resource for resource in package["resources"]
        if resource.get("name", "").strip().lower() == expected
        and resource.get("datastore_active")
    ]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one active table for {mode}, found {len(matches)}")
    return matches[0]


def collect(mode, root, page_size=5000, max_records=None, api=ckan):
    """Publish one snapshot atomically. Never replace a previous full snapshot."""
    if mode not in MODES or not 1 <= page_size <= 10000:
        raise ValueError("Invalid mode or page size (1–10000)")
    if max_records is not None and max_records < 1:
        raise ValueError("max_records must be positive")

    resource = discover(mode, api)
    resource_id = resource["id"]
    started = datetime.now(timezone.utc)
    run_id = f"{started.strftime('%Y%m%dT%H%M%S')}_{uuid4().hex[:8]}"
    parent = Path(root) / ("samples" if max_records is not None else "raw") / mode
    parent.mkdir(parents=True, exist_ok=True)
    temporary = parent / f".{run_id}.tmp"
    destination = parent / run_id
    temporary.mkdir()
    digest = hashlib.sha256()
    offset = 0
    last_id = -1
    expected_total = None
    fields = None
    try:
        with (temporary / "records.ndjson").open("wb") as out:
            while True:
                limit = page_size if max_records is None else min(page_size, max_records - offset)
                if limit <= 0:
                    break
                page = api("datastore_search", resource_id=resource_id,
                           limit=limit, offset=offset, sort="_id asc", include_total=True)
                total = page.get("total")
                if not isinstance(total, int) or page.get("total_was_estimated"):
                    raise RuntimeError("API did not return an exact row count")
                if expected_total is None:
                    expected_total = total
                    fields = page["fields"]
                elif total != expected_total or page["fields"] != fields:
                    raise RuntimeError("Source changed during ingestion; rerun the snapshot")
                records = page["records"]
                if len(records) > limit:
                    raise RuntimeError("API page exceeded requested limit")
                if not records:
                    break
                for row in records:
                    current_id = row.get("_id")
                    if not isinstance(current_id, int) or current_id <= last_id:
                        raise RuntimeError("Missing, duplicate, or out-of-order source _id")
                    last_id = current_id
                    line = (json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
                    out.write(line)
                    digest.update(line)
                    offset += 1
                LOG.info("%s: %s/%s records", mode, offset, expected_total)
                if offset >= expected_total:
                    break
        target = expected_total if max_records is None else min(expected_total, max_records)
        if expected_total is None or target == 0 or offset != target:
            raise RuntimeError(f"Row-count validation failed: got {offset}, expected {target}")
        manifest = {
            "mode": mode, "run_id": run_id, "sample": max_records is not None,
            "source_resource": resource_id, "source_name": resource["name"],
            "source_page": f"https://open.toronto.ca/dataset/ttc-{mode}-delay-data/",
            "source_last_modified": resource.get("last_modified"),
            "started_utc": started.isoformat(),
            "completed_utc": datetime.now(timezone.utc).isoformat(),
            "source_total": expected_total, "row_count": offset,
            "sha256": digest.hexdigest(), "fields": fields,
        }
        (temporary / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(temporary, destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=(*MODES, "all"), default="all")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--max-records", type=int, help="Sample rows per mode, separate from full snapshots")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for mode in MODES if args.mode == "all" else (args.mode,):
        path, manifest = collect(mode, args.data_dir, args.page_size, args.max_records)
        print(f"{mode}: saved {manifest['row_count']:,} of {manifest['source_total']:,} rows to {path}")


if __name__ == "__main__":
    main()
