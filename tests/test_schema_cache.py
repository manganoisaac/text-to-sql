"""The schema snapshot is read, parsed and hashed once, not per request."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import main as api
from embedding import FakeEmbedder, InMemorySchemaIndex
from schema_cache import clear_schema_cache, load_schema_snapshot

SCHEMA_NAME = "schema_context.json"
PROJECT_SCHEMA = Path(__file__).resolve().parents[1] / SCHEMA_NAME


def _count_schema_reads():
    """Patch Path reads so only reads of SCHEMA_NAME are counted."""
    reads = []
    real_text = Path.read_text
    real_bytes = Path.read_bytes

    def counting_text(self, *args, **kwargs):
        if self.name == SCHEMA_NAME:
            reads.append(self)
        return real_text(self, *args, **kwargs)

    def counting_bytes(self, *args, **kwargs):
        if self.name == SCHEMA_NAME:
            reads.append(self)
        return real_bytes(self, *args, **kwargs)

    return reads, patch.object(Path, "read_text", counting_text), patch.object(
        Path, "read_bytes", counting_bytes
    )


class SchemaCacheTest(unittest.TestCase):
    def setUp(self):
        clear_schema_cache()
        self.addCleanup(clear_schema_cache)

    def test_schema_endpoint_reads_the_file_once(self):
        reads, patch_text, patch_bytes = _count_schema_reads()
        with patch_text, patch_bytes:
            first = api.schema()
            second = api.schema()
            third = api.schema()

        self.assertEqual(len(reads), 1, f"the schema file was read {len(reads)} times")
        self.assertEqual(first, second)
        self.assertEqual(second, third)

    def test_second_load_does_not_touch_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            schema_file = Path(directory) / SCHEMA_NAME
            payload = {"schemas": [{"name": "orders", "columns": []}]}
            schema_file.write_text(json.dumps(payload), encoding="utf-8")

            first = load_schema_snapshot(schema_file)
            schema_file.unlink()

            second = load_schema_snapshot(schema_file)
            self.assertIs(first, second)
            self.assertEqual(second.payload, payload)

    def test_hash_matches_the_file_bytes(self):
        raw = PROJECT_SCHEMA.read_bytes()
        snapshot = load_schema_snapshot(PROJECT_SCHEMA)

        self.assertEqual(snapshot.sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(snapshot.payload, json.loads(raw))

    def test_cached_payload_builds_the_same_index_as_from_file(self):
        question = "customers and their orders"
        cached_index = InMemorySchemaIndex(
            load_schema_snapshot(PROJECT_SCHEMA).payload, embedder=FakeEmbedder()
        )
        file_index = InMemorySchemaIndex.from_file(
            PROJECT_SCHEMA, embedder=FakeEmbedder()
        )

        self.assertEqual(cached_index.search(question), file_index.search(question))


if __name__ == "__main__":
    unittest.main()
