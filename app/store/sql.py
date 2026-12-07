"""PostgreSQL store built on SQLAlchemy Core statements over the declarative tables."""

from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import create_engine, delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.store.base import DEFAULTS, DuplicateRecord, In, Lte, Store, new_id
from app.store.models import TABLES

UNIQUE_VIOLATION = "23505"


def _conditions(table, where: dict | None):
    for key, value in (where or {}).items():
        column = table.c[key]
        if isinstance(value, In):
            yield column.in_(value.values)
        elif isinstance(value, Lte):
            yield column <= value.value
        elif value is None:
            yield column.is_(None)
        else:
            yield column == value


class SqlStore(Store):
    def __init__(self, url: str):
        self.engine = create_engine(url, pool_pre_ping=True)
        self._current: ContextVar = ContextVar(f"flowpilot_conn_{id(self)}", default=None)

    @contextmanager
    def transaction(self):
        if self._current.get() is not None:  # join the outer transaction
            yield
            return
        with self.engine.begin() as connection:
            token = self._current.set(connection)
            try:
                yield
            finally:
                self._current.reset(token)

    @contextmanager
    def _connection(self):
        with self.transaction():
            yield self._current.get()

    def insert(self, kind, record):
        table = TABLES[kind]
        row = {**DEFAULTS[kind], **record}
        row.setdefault("id", new_id())
        with self._connection() as connection:
            try:
                with connection.begin_nested():  # a duplicate must not poison the outer transaction
                    connection.execute(insert(table).values(**row))
            except IntegrityError as exc:
                if getattr(exc.orig, "sqlstate", None) == UNIQUE_VIOLATION:
                    raise DuplicateRecord(f"{kind}: duplicate record") from exc
                raise
        return row

    def get(self, kind, record_id):
        return self.first(kind, {"id": record_id})

    def find(self, kind, where=None, *, order_by="created_at", desc=False, limit=None, offset=0):
        table = TABLES[kind]
        column = table.c[order_by]
        query = select(table).where(*_conditions(table, where))
        query = query.order_by(column.desc() if desc else column.asc(), table.c.id).offset(offset)
        if limit is not None:
            query = query.limit(limit)
        with self._connection() as connection:
            return [dict(row) for row in connection.execute(query).mappings()]

    def update(self, kind, record_id, changes, expect=None):
        table = TABLES[kind]
        statement = update(table).where(table.c.id == record_id, *_conditions(table, expect)).values(**changes)
        with self._connection() as connection:
            return connection.execute(statement).rowcount == 1

    def delete(self, kind, record_id):
        table = TABLES[kind]
        with self._connection() as connection:
            connection.execute(delete(table).where(table.c.id == record_id))
