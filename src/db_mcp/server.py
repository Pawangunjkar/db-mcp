"""
DB MCP Server.

Author: Pawan Gunjkar (pawangunjkar@gmail.com)

SQL: PostgreSQL, MySQL/MariaDB, SQLite, Oracle, SQL Server.
NoSQL: MongoDB, Redis, Elasticsearch.
Read and write tools. DROP/TRUNCATE/ALTER and unbounded deletes require confirm=true.
"""

from __future__ import annotations

import json
import os
import sys

from mcp.server.fastmcp import FastMCP

from db_mcp.db_client import DOC_ENGINES, SQL_ENGINES, DbHub

mcp = FastMCP(
    "db",
    instructions=(
        "Database MCP. Call db_connect first, or set DB_ENGINE and DB_URL. "
        "SQL engines: postgresql, mysql, mariadb, sqlite, oracle, sqlserver. "
        "Document engines: mongodb, redis, elasticsearch. "
        "Use db_query for reads and db_insert/db_update/db_delete/db_execute for writes. "
        "Always pass a WHERE clause. DROP, TRUNCATE, ALTER, and deletes need confirm=true."
    ),
)

hub = DbHub()

_engine = os.environ.get("DB_ENGINE", "")
_url = os.environ.get("DB_URL", "")
if _engine and _url:
    print(f"Auto-connecting {_engine} session...", file=sys.stderr)
    try:
        hub.connect(
            session_name=os.environ.get("DB_SESSION", "default"),
            engine_name=_engine,
            url=_url,
            allow_write=os.environ.get("DB_ALLOW_WRITE", "true").lower() != "false",
        )
    except Exception as exc:
        print(f"Auto-connect failed: {exc}", file=sys.stderr)


def _params(raw: str) -> dict:
    if not raw.strip():
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("params_json must be a JSON object")
    return data


@mcp.tool()
def db_connect(engine: str, url: str, session_name: str = "default", allow_write: bool = True) -> str:
    """Connect a named session. engine is postgresql, mysql, mariadb, sqlite, oracle, sqlserver, mongodb, redis, or elasticsearch."""
    try:
        return hub.connect(session_name=session_name, engine_name=engine, url=url, allow_write=allow_write)
    except Exception as exc:
        return f"Connect failed: {exc}"


@mcp.tool()
def db_disconnect(session_name: str = "default") -> str:
    """Disconnect a database session."""
    return hub.disconnect(session_name)


@mcp.tool()
def db_status() -> str:
    """List active database sessions and supported engines."""
    lines = [f"SQL: {', '.join(sorted(SQL_ENGINES))}", f"NoSQL: {', '.join(sorted(DOC_ENGINES))}", ""]
    if not hub.sessions:
        lines.append("No active sessions.")
    for name, session in hub.sessions.items():
        lines.append(f"{name}: {session.engine_name} write={session.allow_write}")
    return "\n".join(lines)


@mcp.tool()
def db_list_tables(schema: str = "", session_name: str = "default") -> str:
    """List tables in a SQL schema. Oracle schema is the owner. Postgres schema is usually public."""
    try:
        return hub.list_tables(session_name, schema)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def db_describe_table(table: str, schema: str = "", session_name: str = "default") -> str:
    """Describe columns of a SQL table."""
    try:
        return hub.describe(session_name, table, schema)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def db_query(sql: str, params_json: str = "{}", limit: int = 50, session_name: str = "default") -> str:
    """Run a read statement. Use :name binds in params_json. Results are capped by limit (max 500)."""
    try:
        return hub.query(session_name, sql, _params(params_json), limit)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def db_execute(sql: str, params_json: str = "{}", confirm: bool = False, session_name: str = "default") -> str:
    """Run a write statement. DROP, TRUNCATE, and ALTER require confirm=true."""
    try:
        return hub.execute(session_name, sql, _params(params_json), confirm)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def db_insert(table: str, values_json: str, schema: str = "", session_name: str = "default") -> str:
    """Insert one row. values_json is a JSON object of column to value."""
    try:
        return hub.insert_row(session_name, table, _params(values_json), schema)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def db_update(
    table: str,
    values_json: str,
    where_sql: str,
    params_json: str = "{}",
    schema: str = "",
    session_name: str = "default",
) -> str:
    """Update rows. where_sql is required, for example id = :id."""
    try:
        return hub.update_rows(session_name, table, _params(values_json), where_sql, _params(params_json), schema)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def db_delete(
    table: str,
    where_sql: str,
    params_json: str = "{}",
    schema: str = "",
    confirm: bool = False,
    session_name: str = "default",
) -> str:
    """Delete rows matching where_sql. confirm=true is required."""
    try:
        return hub.delete_rows(session_name, table, where_sql, _params(params_json), schema, confirm)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def mongo_list_databases(session_name: str = "default") -> str:
    """List MongoDB database names."""
    try:
        return json.dumps(hub.session(session_name).mongo.list_database_names())
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def mongo_list_collections(database: str, session_name: str = "default") -> str:
    """List collections in a MongoDB database."""
    try:
        return json.dumps(hub.session(session_name).mongo[database].list_collection_names())
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def mongo_find(database: str, collection: str, filter_json: str = "{}", limit: int = 20, session_name: str = "default") -> str:
    """Find MongoDB documents."""
    try:
        return hub.mongo_find(session_name, database, collection, _params(filter_json), limit)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def mongo_insert(database: str, collection: str, document_json: str, session_name: str = "default") -> str:
    """Insert one MongoDB document."""
    try:
        return hub.mongo_insert(session_name, database, collection, _params(document_json))
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def mongo_update(
    database: str,
    collection: str,
    filter_json: str,
    update_json: str,
    session_name: str = "default",
) -> str:
    """Update MongoDB documents. update_json should include operators such as $set. Empty filters are refused."""
    try:
        return hub.mongo_update(session_name, database, collection, _params(filter_json), _params(update_json))
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def mongo_delete(database: str, collection: str, filter_json: str, confirm: bool = False, session_name: str = "default") -> str:
    """Delete MongoDB documents matching a non-empty filter. confirm=true is required."""
    try:
        return hub.mongo_delete(session_name, database, collection, _params(filter_json), confirm)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def redis_get(key: str, session_name: str = "default") -> str:
    """GET a Redis key."""
    try:
        return hub.redis_command(session_name, "get", key, "", "")
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def redis_set(key: str, value: str, session_name: str = "default") -> str:
    """SET a Redis key."""
    try:
        return hub.redis_command(session_name, "set", key, value, "")
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def redis_delete(key: str, session_name: str = "default") -> str:
    """DEL a Redis key."""
    try:
        return hub.redis_command(session_name, "delete", key, "", "")
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def redis_keys(pattern: str = "*", session_name: str = "default") -> str:
    """List Redis keys matching a pattern, capped at 200."""
    try:
        return hub.redis_command(session_name, "keys", "", "", pattern)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def es_search(index: str, query_json: str = '{"query":{"match_all":{}}}', session_name: str = "default") -> str:
    """Search an Elasticsearch index."""
    try:
        return hub.es_request(session_name, "POST", f"/{index}/_search", _params(query_json))
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def es_index_document(index: str, document_json: str, doc_id: str = "", session_name: str = "default") -> str:
    """Index one Elasticsearch document. Omit doc_id to let Elasticsearch assign one."""
    try:
        path = f"/{index}/_doc/{doc_id}" if doc_id else f"/{index}/_doc"
        return hub.es_request(session_name, "POST", path, _params(document_json))
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def es_delete_document(index: str, doc_id: str, confirm: bool = False, session_name: str = "default") -> str:
    """Delete one Elasticsearch document. confirm=true is required."""
    if not confirm:
        return "Elasticsearch delete needs confirm=true."
    try:
        return hub.es_request(session_name, "DELETE", f"/{index}/_doc/{doc_id}", None)
    except Exception as exc:
        return f"Error: {exc}"


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
