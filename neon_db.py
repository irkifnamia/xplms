"""Neon backend for XPLMS with a supabase-py compatible surface.

app.py was written against supabase-py (``client.table(...).select(...).eq(...)
.execute().data``, ``client.rpc(...)`` and ``client.storage.from_(...)``).  This
module reproduces the subset of that API the app uses, on top of:

* Neon Postgres through psycopg (rows are returned as JSON, so values have the
  same types PostgREST returned: ISO timestamp strings, numbers, lists, dicts);
* Neon Object Storage through its S3-compatible API (boto3).

Supported query builder calls: select (with count="exact"), insert, update,
upsert (on_conflict, ignore_duplicates), delete, eq, neq, gt, gte, lt, lte,
like, ilike, is_, in_, contains, or_, order, limit, range, single,
maybe_single, execute.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Iterable
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool

__all__ = ["Client", "NeonClient", "APIError", "APIResponse", "create_client"]


class APIError(Exception):
    """Raised for database errors (mirrors postgrest.APIError loosely)."""

    def __init__(self, message: str, code: str | None = None, details: Any = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details


@dataclass
class APIResponse:
    data: Any
    count: int | None = None


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (Decimal,)):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (set, tuple)):
        return list(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    # numpy / pandas scalars
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _clean_nan(value: Any) -> Any:
    if isinstance(value, float) and value != value:  # NaN
        return None
    if isinstance(value, dict):
        return {k: _clean_nan(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean_nan(v) for v in value]
    return value


def _to_json(value: Any) -> str:
    return json.dumps(_clean_nan(value), default=_json_default, allow_nan=False)


def _ident(name: str) -> sql.Composable:
    return sql.Identifier(name.strip().strip('"'))


_SIMPLE_COLUMN = re.compile(r'^\s*("?)[^",()]+\1\s*$')


def _select_list(columns: str) -> sql.Composable:
    columns = (columns or "*").strip()
    if columns == "*":
        return sql.SQL("*")
    parts = []
    # split on commas that are not inside double quotes
    for raw in re.findall(r'(?:"[^"]*"|[^,])+', columns):
        raw = raw.strip()
        if not raw:
            continue
        if raw == "*":
            parts.append(sql.SQL("*"))
        elif _SIMPLE_COLUMN.match(raw):
            parts.append(_ident(raw))
        else:
            raise APIError(f"Unsupported select expression: {raw!r}")
    return sql.SQL(", ").join(parts)


def _as_text(value: Any) -> str | None:
    """Filter values are sent as untyped text so Postgres coerces them to the
    column type, exactly as PostgREST does."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return _to_json(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            value = value.item()
        except Exception:
            pass
    return str(value)


class _Untyped(str):
    """A str dumped with the 'unknown' OID so Postgres infers the type."""


class _UntypedDumper(psycopg.adapt.Dumper):
    oid = 0  # unknown

    def dump(self, obj: Any) -> bytes:
        return str(obj).encode("utf-8")


def _lit(value: Any) -> sql.Composable:
    text = _as_text(value)
    if text is None:
        return sql.SQL("NULL")
    return _Param(text)


class _Param(sql.Composable):
    """Placeholder carrying its own value; rendered as %s with params collected."""

    def __init__(self, value: Any):
        super().__init__(value)
        self.value = value

    def as_string(self, context: Any = None) -> str:  # pragma: no cover - debug
        return "%s"

    def as_bytes(self, context: Any = None) -> bytes:
        return b"%s"


def _render(node: sql.Composable, params: list[Any]) -> sql.Composable:
    """Collect _Param values (in order) and return the composed SQL."""
    if isinstance(node, _Param):
        params.append(_Untyped(node.value) if isinstance(node.value, str) else node.value)
        return sql.Placeholder()
    if isinstance(node, sql.Composed):
        return sql.Composed([_render(child, params) for child in node._obj])
    return node


# ---------------------------------------------------------------- connection


class _Database:
    def __init__(self, dsn: str):
        self._pool = ConnectionPool(
            dsn,
            min_size=0,
            max_size=8,
            open=True,
            timeout=30,
            max_idle=240,
            check=ConnectionPool.check_connection,
            kwargs={
                "autocommit": True,
                "prepare_threshold": None,  # required behind the Neon pooler
            },
            configure=self._configure,
        )
        self._lock = threading.Lock()
        self._columns: dict[str, dict[str, str]] = {}
        self._pkeys: dict[str, list[str]] = {}
        self._functions: dict[str, tuple[list[tuple[str, str]], bool, str]] = {}

    @staticmethod
    def _configure(conn: psycopg.Connection) -> None:
        conn.adapters.register_dumper(_Untyped, _UntypedDumper)

    def run(self, query: sql.Composable, params: list[Any] | None = None) -> list[tuple]:
        try:
            with self._pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, params or None)
                    return cur.fetchall() if cur.description else []
        except psycopg.Error as exc:
            diag = getattr(exc, "diag", None)
            raise APIError(
                str(exc).strip(),
                code=getattr(exc, "sqlstate", None),
                details=getattr(diag, "message_detail", None) if diag else None,
            ) from exc

    def columns(self, table: str) -> dict[str, str]:
        if table not in self._columns:
            rows = self.run(sql.SQL(
                "select a.attname, format_type(a.atttypid, a.atttypmod) "
                "from pg_attribute a where a.attrelid = to_regclass(%s) "
                "and a.attnum > 0 and not a.attisdropped and a.attgenerated = ''"
            ), [f'public."{table}"'])
            if not rows:
                raise APIError(f'relation "public.{table}" does not exist', code="42P01")
            with self._lock:
                self._columns[table] = {name: typ for name, typ in rows}
        return self._columns[table]

    def primary_key(self, table: str) -> list[str]:
        if table not in self._pkeys:
            rows = self.run(sql.SQL(
                "select a.attname from pg_index i join pg_attribute a "
                "on a.attrelid = i.indrelid and a.attnum = any(i.indkey) "
                "where i.indrelid = to_regclass(%s) and i.indisprimary order by a.attnum"
            ), [f'public."{table}"'])
            with self._lock:
                self._pkeys[table] = [r[0] for r in rows]
        return self._pkeys[table]

    def function(self, name: str) -> tuple[list[tuple[str, str]], bool, str]:
        if name not in self._functions:
            rows = self.run(sql.SQL(
                "select coalesce(p.proargnames, '{}'), "
                "coalesce(array(select format_type(t, null) from unnest(p.proargtypes::oid[]) t), '{}'), "
                "p.proretset, format_type(p.prorettype, null) "
                "from pg_proc p where p.pronamespace = 'public'::regnamespace and p.proname = %s "
                "order by p.pronargs desc limit 1"
            ), [name])
            if not rows:
                raise APIError(f"function public.{name} does not exist", code="42883")
            names, types, retset, rettype = rows[0]
            with self._lock:
                self._functions[name] = (list(zip(names, types)), retset, rettype)
        return self._functions[name]


# ------------------------------------------------------------- query builder


_OPS = {"eq": "=", "neq": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=",
        "like": "LIKE", "ilike": "ILIKE"}


class QueryBuilder:
    def __init__(self, db: _Database, table: str):
        self._db = db
        self._table = table
        self._action = "select"
        self._columns = "*"
        self._count: str | None = None
        self._payload: Any = None
        self._on_conflict: str | None = None
        self._ignore_duplicates = False
        self._filters: list[sql.Composable] = []
        self._order: list[sql.Composable] = []
        self._limit: int | None = None
        self._offset: int | None = None
        self._single: str | None = None  # "single" | "maybe"

    # -- actions
    def select(self, columns: str = "*", *_, count: str | None = None, **__) -> "QueryBuilder":
        self._action = "select"
        self._columns = columns
        self._count = count
        return self

    def insert(self, json_data: Any, *_, count: str | None = None, upsert: bool = False,
               **__) -> "QueryBuilder":
        self._action = "upsert" if upsert else "insert"
        self._payload = json_data
        self._count = count
        return self

    def upsert(self, json_data: Any, *_, on_conflict: str = "", ignore_duplicates: bool = False,
               count: str | None = None, **__) -> "QueryBuilder":
        self._action = "upsert"
        self._payload = json_data
        self._on_conflict = on_conflict or None
        self._ignore_duplicates = ignore_duplicates
        self._count = count
        return self

    def update(self, json_data: dict, *_, count: str | None = None, **__) -> "QueryBuilder":
        self._action = "update"
        self._payload = json_data
        self._count = count
        return self

    def delete(self, *_, count: str | None = None, **__) -> "QueryBuilder":
        self._action = "delete"
        self._count = count
        return self

    # -- filters
    def _cmp(self, column: str, op: str, value: Any) -> "QueryBuilder":
        if op in ("LIKE", "ILIKE") and isinstance(value, str):
            value = value.replace("*", "%")
        self._filters.append(sql.SQL("{} {} {}").format(_ident(column), sql.SQL(op), _lit(value)))
        return self

    def eq(self, column: str, value: Any) -> "QueryBuilder":
        if value is None:
            return self.is_(column, None)
        return self._cmp(column, "=", value)

    def neq(self, column: str, value: Any) -> "QueryBuilder":
        if value is None:
            return self.not_is(column, None)
        return self._cmp(column, "<>", value)

    def gt(self, column: str, value: Any) -> "QueryBuilder":
        return self._cmp(column, ">", value)

    def gte(self, column: str, value: Any) -> "QueryBuilder":
        return self._cmp(column, ">=", value)

    def lt(self, column: str, value: Any) -> "QueryBuilder":
        return self._cmp(column, "<", value)

    def lte(self, column: str, value: Any) -> "QueryBuilder":
        return self._cmp(column, "<=", value)

    def like(self, column: str, pattern: str) -> "QueryBuilder":
        return self._cmp(column, "LIKE", pattern)

    def ilike(self, column: str, pattern: str) -> "QueryBuilder":
        return self._cmp(column, "ILIKE", pattern)

    def is_(self, column: str, value: Any) -> "QueryBuilder":
        keyword = {None: "NULL", "null": "NULL", True: "TRUE", "true": "TRUE",
                   False: "FALSE", "false": "FALSE"}.get(value, None)
        if keyword is None:
            raise APIError(f"Unsupported is_ value: {value!r}")
        self._filters.append(sql.SQL("{} IS {}").format(_ident(column), sql.SQL(keyword)))
        return self

    def not_is(self, column: str, value: Any) -> "QueryBuilder":
        self.is_(column, value)
        last = self._filters.pop()
        self._filters.append(sql.SQL("NOT ({})").format(last))
        return self

    def in_(self, column: str, values: Iterable[Any]) -> "QueryBuilder":
        values = list(values)
        if not values:
            self._filters.append(sql.SQL("FALSE"))
            return self
        self._filters.append(sql.SQL("{} IN ({})").format(
            _ident(column), sql.SQL(", ").join(_lit(v) for v in values)))
        return self

    def contains(self, column: str, value: Any) -> "QueryBuilder":
        col_type = self._db.columns(self._table).get(column.strip('"'), "")
        if col_type.endswith("[]"):
            items = ",".join('"' + str(v).replace('\\', '\\\\').replace('"', '\\"') + '"'
                             for v in value)
            literal = "{" + items + "}"
        else:
            literal = _to_json(value)
        self._filters.append(sql.SQL("{} @> {}").format(_ident(column), _lit(literal)))
        return self

    def or_(self, filters: str, *_, **__) -> "QueryBuilder":
        parts = []
        for term in _split_top_level(filters):
            column, op, value = term.split(".", 2)
            if op == "is":
                parts.append(sql.SQL("{} IS {}").format(_ident(column), sql.SQL(value.upper())))
            elif op == "in":
                vals = [v.strip().strip('"') for v in value.strip("()").split(",") if v.strip()]
                parts.append(sql.SQL("{} IN ({})").format(
                    _ident(column), sql.SQL(", ").join(_lit(v) for v in vals)))
            elif op in _OPS:
                if op in ("like", "ilike"):
                    value = value.replace("*", "%")
                parts.append(sql.SQL("{} {} {}").format(
                    _ident(column), sql.SQL(_OPS[op]), _lit(value.strip('"'))))
            else:
                raise APIError(f"Unsupported or_ operator: {op}")
        self._filters.append(sql.SQL("({})").format(sql.SQL(" OR ").join(parts)))
        return self

    def filter(self, column: str, operator: str, criteria: Any) -> "QueryBuilder":
        if operator in _OPS:
            return self._cmp(column, _OPS[operator], criteria)
        if operator == "is":
            return self.is_(column, criteria)
        raise APIError(f"Unsupported filter operator: {operator}")

    def match(self, query: dict[str, Any]) -> "QueryBuilder":
        for column, value in query.items():
            self.eq(column, value)
        return self

    # -- modifiers
    def order(self, column: str, *_, desc: bool = False, nullsfirst: bool | None = None,
              **__) -> "QueryBuilder":
        clause = sql.SQL("{} {}").format(_ident(column), sql.SQL("DESC" if desc else "ASC"))
        if nullsfirst is not None:
            clause = sql.SQL("{} {}").format(
                clause, sql.SQL("NULLS FIRST" if nullsfirst else "NULLS LAST"))
        self._order.append(clause)
        return self

    def limit(self, size: int, *_, **__) -> "QueryBuilder":
        self._limit = int(size)
        return self

    def range(self, start: int, end: int, *_, **__) -> "QueryBuilder":
        self._offset = int(start)
        self._limit = int(end) - int(start) + 1
        return self

    def single(self) -> "QueryBuilder":
        self._single = "single"
        return self

    def maybe_single(self) -> "QueryBuilder":
        self._single = "maybe"
        return self

    # -- execution
    def _where(self) -> sql.Composable:
        if not self._filters:
            return sql.SQL("")
        return sql.SQL(" WHERE ") + sql.SQL(" AND ").join(self._filters)

    def _tail(self) -> sql.Composable:
        out = sql.SQL("")
        if self._order:
            out += sql.SQL(" ORDER BY ") + sql.SQL(", ").join(self._order)
        if self._limit is not None:
            out += sql.SQL(" LIMIT {}").format(sql.Literal(self._limit))
        if self._offset is not None:
            out += sql.SQL(" OFFSET {}").format(sql.Literal(self._offset))
        return out

    def _rows_payload(self) -> tuple[list[dict], list[str]]:
        rows = self._payload if isinstance(self._payload, list) else [self._payload]
        rows = [dict(r) for r in rows]
        known = self._db.columns(self._table)
        cols: list[str] = []
        for row in rows:
            for key in row:
                if key not in cols:
                    if key not in known:
                        raise APIError(
                            f"Could not find the '{key}' column of '{self._table}'", code="PGRST204")
                    cols.append(key)
        return rows, cols

    def execute(self) -> APIResponse:
        table = sql.Identifier("public", self._table)
        params: list[Any] = []
        count: int | None = None
        where = self._where()

        if self._action == "select":
            inner = sql.SQL("SELECT {} FROM {}").format(_select_list(self._columns), table)
            inner = inner + where + self._tail()
            query = sql.SQL("SELECT coalesce(json_agg(t), '[]'::json) FROM ({}) t").format(inner)
            if self._count:
                cparams: list[Any] = []
                cq = _render(sql.SQL("SELECT count(*) FROM {}").format(table) + where, cparams)
                count = int(self._db.run(cq, cparams)[0][0])
        elif self._action in ("insert", "upsert"):
            rows, cols = self._rows_payload()
            if not cols:  # inserting rows of defaults only
                query = sql.SQL(
                    "WITH t AS (INSERT INTO {} DEFAULT VALUES RETURNING *) "
                    "SELECT coalesce(json_agg(t), '[]'::json) FROM t").format(table)
            else:
                col_ids = sql.SQL(", ").join(_ident(c) for c in cols)
                # Missing keys use column defaults, like PostgREST (missing=default)
                src = sql.SQL(
                    "SELECT {sel} FROM json_populate_recordset(NULL::{tbl}, {payload}::json) r"
                ).format(
                    sel=sql.SQL(", ").join(
                        sql.SQL("r.{}").format(_ident(c)) for c in cols),
                    tbl=table, payload=_Param(_to_json(rows)))
                # Apply defaults for keys absent in some rows (null-filled otherwise)
                if any(set(cols) - set(r) for r in rows):
                    src = self._defaults_aware_source(table, rows, cols)
                insert = sql.SQL("INSERT INTO {} ({}) ").format(table, col_ids) + src
                if self._action == "upsert":
                    conflict = (
                        [c.strip() for c in self._on_conflict.split(",")]
                        if self._on_conflict else self._db.primary_key(self._table))
                    target = sql.SQL(", ").join(_ident(c) for c in conflict)
                    updates = [c for c in cols if c not in conflict]
                    if self._ignore_duplicates or not updates:
                        insert += sql.SQL(" ON CONFLICT ({}) DO NOTHING").format(target)
                    else:
                        insert += sql.SQL(" ON CONFLICT ({}) DO UPDATE SET {}").format(
                            target, sql.SQL(", ").join(
                                sql.SQL("{} = EXCLUDED.{}").format(_ident(c), _ident(c))
                                for c in updates))
                query = sql.SQL(
                    "WITH t AS ({} RETURNING *) SELECT coalesce(json_agg(t), '[]'::json) FROM t"
                ).format(insert)
        elif self._action == "update":
            rows, cols = self._rows_payload()
            if not cols:
                return APIResponse(data=[], count=0)
            sets = sql.SQL(", ").join(
                sql.SQL("{c} = r.{c}").format(c=_ident(c)) for c in cols)
            query = sql.SQL(
                "WITH t AS (UPDATE {tbl} SET {sets} FROM json_populate_record(NULL::{tbl}, "
                "{payload}::json) r{where} RETURNING {tbl}.*) "
                "SELECT coalesce(json_agg(t), '[]'::json) FROM t"
            ).format(tbl=table, sets=sets, payload=_Param(_to_json(rows[0])),
                     where=self._qualified_where())
        elif self._action == "delete":
            query = sql.SQL(
                "WITH t AS (DELETE FROM {}{} RETURNING *) "
                "SELECT coalesce(json_agg(t), '[]'::json) FROM t").format(table, where)
        else:  # pragma: no cover
            raise APIError(f"Unknown action {self._action}")

        rendered = _render(query, params)
        result = self._db.run(rendered, params)
        data = result[0][0] if result else []
        if data is None:
            data = []
        if self._action != "select" or count is None:
            count = len(data) if self._count else None
        if self._single:
            if len(data) == 1:
                data = data[0]
            elif self._single == "maybe" and not data:
                data = None
            else:
                raise APIError(
                    "JSON object requested, multiple (or no) rows returned",
                    code="PGRST116", details=f"The result contains {len(data)} rows")
        return APIResponse(data=data, count=count)

    def _qualified_where(self) -> sql.Composable:
        # Filters reference bare column names; in UPDATE ... FROM r they would be
        # ambiguous with the record alias r, so qualify them with the table.
        if not self._filters:
            return sql.SQL("")
        qualified = [_qualify(f, self._table) for f in self._filters]
        return sql.SQL(" WHERE ") + sql.SQL(" AND ").join(qualified)

    def _defaults_aware_source(self, table: sql.Composable, rows: list[dict],
                               cols: list[str]) -> sql.Composable:
        # Rows with different key sets: insert row by row so missing keys get
        # their column DEFAULT instead of NULL.
        selects = []
        for row in rows:
            values = [
                _Param(_to_json(row[c])) if c in row else None for c in cols
            ]
            exprs = []
            for c, v in zip(cols, values):
                if v is None:
                    exprs.append(sql.SQL("DEFAULT"))
                else:
                    exprs.append(sql.SQL("(SELECT r.{c} FROM json_populate_record(NULL::{t}, "
                                         "json_build_object({k}, {v}::json)) r)").format(
                        c=_ident(c), t=table, k=sql.Literal(c), v=v))
            selects.append(sql.SQL("({})").format(sql.SQL(", ").join(exprs)))
        return sql.SQL("VALUES ") + sql.SQL(", ").join(selects)


def _qualify(node: sql.Composable, table: str) -> sql.Composable:
    if isinstance(node, sql.Identifier) and len(node._obj) == 1:
        return sql.Identifier("public", table, node._obj[0])
    if isinstance(node, sql.Composed):
        return sql.Composed([_qualify(child, table) for child in node._obj])
    return node


def _split_top_level(text: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current.strip())
    return parts


class RPCBuilder:
    def __init__(self, db: _Database, name: str, params: dict[str, Any] | None):
        self._db = db
        self._name = name
        self._params = params or {}

    def execute(self) -> APIResponse:
        args, retset, rettype = self._db.function(self._name)
        types = {n: t for n, t in args}
        call_args = []
        for key, value in self._params.items():
            if key not in types:
                raise APIError(f"function {self._name} has no argument {key}", code="PGRST202")
            if isinstance(value, (dict, list)) and types[key] in ("json", "jsonb"):
                value = _to_json(value)
            call_args.append(sql.SQL("{} => {}::{}").format(
                _ident(key), _Param(_as_text(value)) if value is not None else sql.SQL("NULL"),
                sql.SQL(types[key])))
        call = sql.SQL("{}({})").format(
            sql.Identifier("public", self._name), sql.SQL(", ").join(call_args))
        if rettype == "void":
            query = sql.SQL("SELECT {}::text, NULL::json").format(call)
        elif retset:
            query = sql.SQL("SELECT coalesce(json_agg(t), '[]'::json) FROM {} t").format(call)
        else:
            query = sql.SQL("SELECT to_json({})").format(call)
        params: list[Any] = []
        rows = self._db.run(_render(query, params), params)
        if rettype == "void":
            return APIResponse(data=None)
        return APIResponse(data=rows[0][0] if rows else None)


# ------------------------------------------------------------------ storage


class StorageBucket:
    def __init__(self, s3: Any, bucket: str):
        self._s3 = s3
        self._bucket = bucket

    def upload(self, path: str, file: bytes, file_options: dict | None = None) -> dict:
        options = {k.lower(): v for k, v in (file_options or {}).items()}
        content_type = options.get("content-type") or options.get("contenttype") \
            or "application/octet-stream"
        upsert = str(options.get("upsert", "false")).lower() == "true"
        if not upsert:
            try:
                self._s3.head_object(Bucket=self._bucket, Key=path)
                raise APIError("The resource already exists", code="409")
            except APIError:
                raise
            except Exception:
                pass
        if hasattr(file, "read"):
            file = file.read()
        self._s3.put_object(Bucket=self._bucket, Key=path, Body=file, ContentType=content_type)
        return {"path": path, "Key": f"{self._bucket}/{path}"}

    def download(self, path: str, *_, **__) -> bytes:
        return self._s3.get_object(Bucket=self._bucket, Key=path)["Body"].read()

    def remove(self, paths: list[str] | str) -> list[dict]:
        if isinstance(paths, str):
            paths = [paths]
        for path in paths:
            self._s3.delete_object(Bucket=self._bucket, Key=path)
        return [{"name": p} for p in paths]

    def create_signed_url(self, path: str, expires_in: int, options: dict | None = None) -> dict:
        params = {"Bucket": self._bucket, "Key": path}
        if options and options.get("download"):
            name = options["download"] if isinstance(options["download"], str) else path.rsplit("/", 1)[-1]
            params["ResponseContentDisposition"] = f'attachment; filename="{name}"'
        url = self._s3.generate_presigned_url("get_object", Params=params,
                                              ExpiresIn=int(expires_in))
        return {"signedURL": url, "signedUrl": url, "path": path}

    def list(self, path: str | None = None, *_, **__) -> list[dict]:
        prefix = (path.rstrip("/") + "/") if path else ""
        out = []
        for page in self._s3.get_paginator("list_objects_v2").paginate(
                Bucket=self._bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                out.append({"name": obj["Key"][len(prefix):],
                            "metadata": {"size": obj["Size"]},
                            "updated_at": obj["LastModified"].isoformat()})
        return out


class Storage:
    def __init__(self, endpoint: str | None, region: str | None, key_id: str | None,
                 secret: str | None):
        self._args = (endpoint, region, key_id, secret)
        self._client = None

    def _s3(self) -> Any:
        if self._client is None:
            endpoint, region, key_id, secret = self._args
            if not (endpoint and key_id and secret):
                raise APIError("Neon Object Storage is not configured (NEON_S3_* secrets).")
            import boto3
            from botocore.config import Config
            self._client = boto3.client(
                "s3", endpoint_url=endpoint, region_name=region or "ap-southeast-1",
                aws_access_key_id=key_id, aws_secret_access_key=secret,
                config=Config(s3={"addressing_style": "path"}, signature_version="s3v4",
                              request_checksum_calculation="when_required",
                              response_checksum_validation="when_required",
                              retries={"max_attempts": 5, "mode": "adaptive"}),
            )
        return self._client

    def from_(self, bucket: str) -> StorageBucket:
        return StorageBucket(self._s3(), bucket)


# ------------------------------------------------------------------- client


_DATABASES: dict[str, _Database] = {}
_DATABASES_LOCK = threading.Lock()


def _database(dsn: str) -> _Database:
    """One shared connection pool per database URL for the whole process."""
    with _DATABASES_LOCK:
        if dsn not in _DATABASES:
            _DATABASES[dsn] = _Database(dsn)
        return _DATABASES[dsn]


class NeonClient:
    def __init__(self, database_url: str, storage: Storage):
        self._db = _database(database_url)
        self.storage = storage

    def table(self, name: str) -> QueryBuilder:
        return QueryBuilder(self._db, name)

    from_ = table

    def rpc(self, fn: str, params: dict[str, Any] | None = None, *_, **__) -> RPCBuilder:
        return RPCBuilder(self._db, fn, params)


Client = NeonClient


def create_client(database_url: str, *, s3_endpoint: str | None = None,
                  s3_region: str | None = None, s3_access_key_id: str | None = None,
                  s3_secret_access_key: str | None = None) -> NeonClient:
    return NeonClient(database_url, Storage(s3_endpoint, s3_region, s3_access_key_id,
                                            s3_secret_access_key))
