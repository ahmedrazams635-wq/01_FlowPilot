"""Thread-safe in-memory store for tests and the offline demo. Not for production."""

import copy
import threading
from contextlib import contextmanager

from app.store.base import DEFAULTS, UNIQUE, DuplicateRecord, In, Lte, Store, new_id


def _matches(row: dict, where: dict) -> bool:
    for key, expected in where.items():
        actual = row.get(key)
        if isinstance(expected, In):
            if actual not in expected.values:
                return False
        elif isinstance(expected, Lte):
            if actual is None or actual > expected.value:
                return False
        elif actual != expected:
            return False
    return True


class MemoryStore(Store):
    def __init__(self):
        self._data: dict[str, dict[str, dict]] = {kind: {} for kind in UNIQUE}
        self._lock = threading.RLock()
        self._depth = 0

    def _check_unique(self, kind: str, row: dict):
        for columns in UNIQUE[kind]:
            if any(row.get(c) is None for c in columns):
                continue
            for other in self._data[kind].values():
                if other["id"] != row["id"] and all(other.get(c) == row[c] for c in columns):
                    raise DuplicateRecord(f"{kind}: duplicate {', '.join(columns)}")

    def insert(self, kind, record):
        with self._lock:
            row = {**DEFAULTS[kind], **copy.deepcopy(record)}
            row.setdefault("id", new_id())
            if row["id"] in self._data[kind]:
                raise DuplicateRecord(f"{kind}: duplicate id")
            self._check_unique(kind, row)
            self._data[kind][row["id"]] = row
            return copy.deepcopy(row)

    def get(self, kind, record_id):
        with self._lock:
            return copy.deepcopy(self._data[kind].get(record_id))

    def find(self, kind, where=None, *, order_by="created_at", desc=False, limit=None, offset=0):
        with self._lock:
            rows = [r for r in self._data[kind].values() if _matches(r, where or {})]
            # sorted() is stable, so equal timestamps keep insertion order
            rows = sorted(rows, key=lambda r: (r.get(order_by) is not None, r.get(order_by)))
            if desc:
                rows.reverse()
            rows = rows[offset:] if limit is None else rows[offset : offset + limit]
            return copy.deepcopy(rows)

    def update(self, kind, record_id, changes, expect=None):
        with self._lock:
            row = self._data[kind].get(record_id)
            if row is None or not _matches(row, expect or {}):
                return False
            candidate = {**row, **copy.deepcopy(changes)}
            self._check_unique(kind, candidate)
            self._data[kind][record_id] = candidate
            return True

    def delete(self, kind, record_id):
        with self._lock:
            self._data[kind].pop(record_id, None)

    @contextmanager
    def transaction(self):
        with self._lock:
            snapshot = copy.deepcopy(self._data) if self._depth == 0 else None
            self._depth += 1
            try:
                yield
            except BaseException:
                if snapshot is not None:
                    self._data = snapshot
                raise
            finally:
                self._depth -= 1
