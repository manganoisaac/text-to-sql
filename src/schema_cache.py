"""Read, parse and hash ``schema_context.json`` once per process.

The schema snapshot is static during a run, but ``/v1/schema`` and every
``/v1/query`` used to read and parse the whole file again. The parsed payload
and the SHA-256 of the file bytes are now cached per resolved path, so the disk
read, the JSON parse and the hash happen once.

The snapshot is cached for the life of the process: after
``schema_introspector.py`` regenerates the file, restart the service (or call
:func:`clear_schema_cache`) to pick up the new schema.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_SCHEMA_FILE = Path(__file__).resolve().parent.parent / "schema_context.json"


@dataclass(frozen=True)
class SchemaSnapshot:
    """A parsed schema payload, the hash of its file and where it came from."""

    path: Path
    payload: Any
    sha256: str


_snapshots: dict[Path, SchemaSnapshot] = {}


def load_schema_snapshot(path: str | Path | None = None) -> SchemaSnapshot:
    """Return the snapshot for ``path``, reading the file only the first time.

    The returned ``payload`` is shared by every caller and must be treated as
    read-only.
    """
    snapshot_path = (
        DEFAULT_SCHEMA_FILE if path is None else Path(path).resolve()
    )

    cached = _snapshots.get(snapshot_path)
    if cached is not None:
        return cached

    raw = snapshot_path.read_bytes()
    snapshot = SchemaSnapshot(
        path=snapshot_path,
        payload=json.loads(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    _snapshots[snapshot_path] = snapshot
    return snapshot


def clear_schema_cache() -> None:
    """Drop every cached snapshot; the next load re-reads from disk."""
    _snapshots.clear()
