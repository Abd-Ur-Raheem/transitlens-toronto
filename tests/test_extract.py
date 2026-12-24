import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from transit.extract import collect, discover


def mock_api(rows, reported_total=None):
    def api(action, **params):
        if action == "package_show":
            return {"resources": [
                {"name": "TTC Subway Delay Data since 2025", "id": "demo", "datastore_active": True},
                {"name": "TTC Subway Delay Data since 2025.csv", "id": "export", "datastore_active": False},
            ]}
        start, limit = params["offset"], params["limit"]
        return {"records": rows[start:start+limit],
                "fields": [{"id": "_id", "type": "int"}],
                "total": len(rows) if reported_total is None else reported_total,
                "total_was_estimated": False}
    return api


class ExtractionTests(unittest.TestCase):
    def test_resource_discovery(self):
        self.assertEqual(discover("subway", mock_api([]))["id"], "demo")

    def test_pagination_and_manifest(self):
        rows = [{"_id": i, "Station": "TEST"} for i in range(1, 8)]
        with tempfile.TemporaryDirectory() as directory:
            path, manifest = collect("subway", directory, 3, api=mock_api(rows))
            data = (path / "records.ndjson").read_bytes()
            self.assertEqual([json.loads(line) for line in data.splitlines()], rows)
            self.assertEqual(manifest["row_count"], 7)
            self.assertEqual(manifest["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(json.loads((path / "manifest.json").read_text()), manifest)

    def test_sample_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            path, manifest = collect("subway", directory, 2, 3, mock_api([{"_id": i} for i in range(1, 6)]))
            self.assertIn("samples", path.parts)
            self.assertEqual(manifest["row_count"], 3)
            self.assertTrue(manifest["sample"])

    def test_duplicate_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                collect("subway", directory, 1, api=mock_api([{"_id": 1}, {"_id": 1}]))
            self.assertEqual(list((Path(directory) / "raw" / "subway").iterdir()), [])

    def test_truncated_source_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                collect("subway", directory, api=mock_api([{"_id": 1}], reported_total=2))
            self.assertEqual(list((Path(directory) / "raw" / "subway").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
