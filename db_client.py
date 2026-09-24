"""Multi-engine database client for the DB MCP server.

SQL engines use SQLAlchemy. MongoDB, Redis, and Elasticsearch use their native clients.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

SQL_ENGINES = {"postgresql", "mysql", "mariadb", "sqlite", "oracle", "sqlserver"}
DOC_ENGINES = {"mongodb", "redis", "elasticsearch"}
DESTRUCTIVE = re.compile(
    r"\b(drop\s+(table|database|schema|index)|truncate\s+table|alter\s+table)\b",
    re.IGNORECASE,
)
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$.]*$")


@dataclass
class DbSession:
    name: str
    engine_name: str
    url: str
    allow_write: bool = True
    sql: Engine | None = None
    mongo: Any = None
    redis: Any = None
    es_url: str = ""
    es_headers: dict[str, str] = field(default_factory=dict)


class DbHub:
    def __init__(self) -> None:
        self.sessions: dict[str, DbSession] = {}

    def connect(
        self,
        *,
        session_name: str,
        engine_name: str,
        url: str,
        allow_write: bool = True,
    ) -> str:
        engine_name = engine_name.lower().strip()
        if engine_name not in SQL_ENGINES | DOC_ENGINES:
            return f"Unknown engine '{engine_name}'. Use one of: {', '.join(sorted(SQL_ENGINES | DOC_ENGINES))}"
        session = DbSession(name=session_name, engine_name=engine_name, url=url, allow_write=allow_write)
        if engine_name in SQL_ENGINES:
            session.sql = create_engine(url, pool_pre_ping=True)
            with session.sql.connect() as conn:
                conn.execute(text("SELECT 1 FROM DUAL" if engine_name == "oracle" else "SELECT 1"))
        elif engine_name == "mongodb":
            from pymongo import MongoClient

            session.mongo = MongoClient(url, serverSelectionTimeoutMS=5000)
            session.mongo.admin.command("ping")
        elif engine_name == "redis":
            import redis

            session.redis = redis.Redis.from_url(url, decode_responses=True)
            session.redis.ping()
        else:
            session.es_url = url.rstrip("/")
            session.es_headers = {"Content-Type": "application/json"}
            token = os.environ.get("ES_API_KEY", "")
            if token:
                session.es_headers["Authorization"] = f"ApiKey {token}"
            with httpx.Client(timeout=15) as client:
                response = client.get(session.es_url, headers=session.es_headers)
                response.raise_for_status()
        self.sessions[session_name] = session
        return f"Connected session '{session_name}' to {engine_name}."

    def session(self, name: str) -> DbSession:
        if name not in self.sessions:
            raise KeyError(f"No session '{name}'. Call db_connect first.")
        return self.sessions[name]

    def disconnect(self, name: str) -> str:
        session = self.sessions.pop(name, None)
        if not session:
            return f"No session '{name}'."
        if session.sql:
            session.sql.dispose()
        if session.mongo:
            session.mongo.close()
        if session.redis:
            session.redis.close()
        return f"Disconnected '{name}'."

    def _sql(self, name: str) -> DbSession:
        session = self.session(name)
        if session.engine_name not in SQL_ENGINES or session.sql is None:
            raise TypeError(f"Session '{name}' is {session.engine_name}, not a SQL engine.")
        return session

    def _guard_write(self, session: DbSession, sql: str, confirm: bool) -> str | None:
        if not session.allow_write:
            return "Writes are disabled for this session (allow_write=false)."
        if DESTRUCTIVE.search(sql) and not confirm:
            return "DROP, TRUNCATE, and ALTER need confirm=true."
        return None

    def query(self, session_name: str, sql: str, params: dict | None, limit: int) -> str:
        session = self._sql(session_name)
        limit = max(1, min(limit, 500))
        with session.sql.connect() as conn:
            result = conn.execute(text(sql), params or {})
            if not result.returns_rows:
                return "Statement returned no rows."
            rows = []
            for index, row in enumerate(result):
                if index >= limit:
                    break
                rows.append(dict(row._mapping))
        return json.dumps({"rowCount": len(rows), "limit": limit, "rows": rows}, default=str, indent=2)

    def execute(self, session_name: str, sql: str, params: dict | None, confirm: bool) -> str:
        session = self._sql(session_name)
        blocked = self._guard_write(session, sql, confirm)
        if blocked:
            return blocked
        with session.sql.begin() as conn:
            result = conn.execute(text(sql), params or {})
            count = result.rowcount
        return f"Executed. rowcount={count}."

    def list_tables(self, session_name: str, schema: str) -> str:
        session = self._sql(session_name)
        inspector = inspect(session.sql)
        names = inspector.get_table_names(schema=schema or None)
        return json.dumps({"schema": schema or "default", "tables": names}, indent=2)

    def describe(self, session_name: str, table: str, schema: str) -> str:
        if not IDENT.match(table):
            return "Table name must be a plain identifier."
        session = self._sql(session_name)
        inspector = inspect(session.sql)
        columns = inspector.get_columns(table, schema=schema or None)
        slim = [{"name": c["name"], "type": str(c["type"]), "nullable": c.get("nullable")} for c in columns]
        return json.dumps({"table": table, "columns": slim}, indent=2)

    def insert_row(self, session_name: str, table: str, values: dict, schema: str) -> str:
        if not IDENT.match(table) or any(not IDENT.match(k) for k in values):
            return "Table and column names must be plain identifiers."
        session = self._sql(session_name)
        blocked = self._guard_write(session, "insert", False)
        if blocked:
            return blocked
        qualified = f"{schema}.{table}" if schema else table
        cols = ", ".join(values)
        binds = ", ".join(f":{key}" for key in values)
        sql = f"INSERT INTO {qualified} ({cols}) VALUES ({binds})"
        with session.sql.begin() as conn:
            conn.execute(text(sql), values)
        return f"Inserted 1 row into {qualified}."

    def update_rows(self, session_name: str, table: str, values: dict, where_sql: str, params: dict, schema: str) -> str:
        if not IDENT.match(table) or any(not IDENT.match(k) for k in values):
            return "Table and column names must be plain identifiers."
        if not where_sql.strip():
            return "Refusing UPDATE without a WHERE clause."
        session = self._sql(session_name)
        blocked = self._guard_write(session, "update", False)
        if blocked:
            return blocked
        qualified = f"{schema}.{table}" if schema else table
        sets = ", ".join(f"{key} = :set_{key}" for key in values)
        bound = {f"set_{key}": value for key, value in values.items()}
        bound.update(params)
        sql = f"UPDATE {qualified} SET {sets} WHERE {where_sql}"
        with session.sql.begin() as conn:
            result = conn.execute(text(sql), bound)
        return f"Updated rowcount={result.rowcount} on {qualified}."

    def delete_rows(self, session_name: str, table: str, where_sql: str, params: dict, schema: str, confirm: bool) -> str:
        if not IDENT.match(table):
            return "Table name must be a plain identifier."
        if not where_sql.strip():
            return "Refusing DELETE without a WHERE clause."
        if not confirm:
            return "DELETE needs confirm=true."
        session = self._sql(session_name)
        blocked = self._guard_write(session, "delete", confirm)
        if blocked and "confirm" in blocked:
            return blocked
        if blocked:
            return blocked
        qualified = f"{schema}.{table}" if schema else table
        sql = f"DELETE FROM {qualified} WHERE {where_sql}"
        with session.sql.begin() as conn:
            result = conn.execute(text(sql), params)
        return f"Deleted rowcount={result.rowcount} from {qualified}."

    def mongo_find(self, session_name: str, database: str, collection: str, filt: dict, limit: int) -> str:
        session = self.session(session_name)
        docs = list(session.mongo[database][collection].find(filt).limit(max(1, min(limit, 200))))
        return json.dumps({"count": len(docs), "docs": docs}, default=str, indent=2)

    def mongo_insert(self, session_name: str, database: str, collection: str, document: dict) -> str:
        session = self.session(session_name)
        if not session.allow_write:
            return "Writes are disabled for this session."
        result = session.mongo[database][collection].insert_one(document)
        return f"Inserted _id={result.inserted_id}."

    def mongo_update(self, session_name: str, database: str, collection: str, filt: dict, update: dict) -> str:
        session = self.session(session_name)
        if not session.allow_write:
            return "Writes are disabled for this session."
        if not filt:
            return "Refusing Mongo update with an empty filter."
        result = session.mongo[database][collection].update_many(filt, update)
        return f"matched={result.matched_count} modified={result.modified_count}."

    def mongo_delete(self, session_name: str, database: str, collection: str, filt: dict, confirm: bool) -> str:
        session = self.session(session_name)
        if not session.allow_write:
            return "Writes are disabled for this session."
        if not filt:
            return "Refusing Mongo delete with an empty filter."
        if not confirm:
            return "Mongo delete needs confirm=true."
        result = session.mongo[database][collection].delete_many(filt)
        return f"deleted={result.deleted_count}."

    def redis_command(self, session_name: str, action: str, key: str, value: str, pattern: str) -> str:
        session = self.session(session_name)
        client = session.redis
        if action == "get":
            return json.dumps({"key": key, "value": client.get(key)})
        if action == "set":
            if not session.allow_write:
                return "Writes are disabled for this session."
            client.set(key, value)
            return f"SET {key}."
        if action == "delete":
            if not session.allow_write:
                return "Writes are disabled for this session."
            return f"DEL count={client.delete(key)}."
        if action == "keys":
            keys = client.keys(pattern or "*")[:200]
            return json.dumps({"keys": keys}, indent=2)
        if action == "info":
            return json.dumps(client.info("memory"), default=str, indent=2)
        return "Unknown redis action."

    def es_request(self, session_name: str, method: str, path: str, body: dict | None) -> str:
        session = self.session(session_name)
        if method.upper() not in {"GET", "POST"} and not session.allow_write:
            return "Writes are disabled for this session."
        with httpx.Client(timeout=30) as client:
            response = client.request(
                method,
                f"{session.es_url}{path}",
                headers=session.es_headers,
                json=body,
            )
        return response.text[:8000]
