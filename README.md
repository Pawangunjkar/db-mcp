# DB MCP Server

> A Python **Model Context Protocol (MCP)** server for querying and updating SQL and NoSQL databases — supporting **PostgreSQL, MySQL/MariaDB, SQLite, Oracle, SQL Server, MongoDB, Redis, and Elasticsearch** with named sessions and write-safety guardrails.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![MCP Protocol](https://img.shields.io/badge/protocol-MCP-green.svg)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Overview

**DB MCP Server** lets an AI assistant inspect schemas, run parameterized queries, and perform guarded updates across SQL and NoSQL engines over `stdio` without opening external database clients.

- **Named sessions:** `DbHub` maintains multiple named connections (`default` or custom `session_name`) and routes each tool call to the matching driver.
- **SQL & NoSQL in one server:** Uses SQLAlchemy (with `psycopg`, `pymysql`, `oracledb` thin mode, `pymssql`, and `sqlite`), `pymongo`, `redis-py`, and `httpx` for Elasticsearch.
- **Write safety:** `UPDATE` and `DELETE` require a `WHERE` clause; DDL (`DROP`, `TRUNCATE`, `ALTER`) and document/key deletes require `confirm=true`; setting `DB_ALLOW_WRITE=false` enforces read-only mode.

---

## How It Works

```mermaid
flowchart TB
  subgraph L1["Layer 1 — AI Client"]
    IDE["Cursor, Claude, Windsurf, VS Code"]
  end

  subgraph L2["Layer 2 — MCP Server"]
    SRV["db-mcp (FastMCP)"]
    HUB["DbHub named sessions"]
  end

  subgraph L3["Layer 3 — Drivers"]
    SA["SQLAlchemy"]
    MG["PyMongo"]
    RD["redis-py"]
    ES["HTTP client"]
  end

  subgraph L4["Layer 4 — Databases"]
    PG["PostgreSQL / MySQL / SQLite"]
    OR["Oracle / SQL Server"]
    MO["MongoDB"]
    RE["Redis"]
    EL["Elasticsearch"]
  end

  IDE -->|"db_query / db_insert / mongo_find"| SRV
  SRV --> HUB
  HUB --> SA
  HUB --> MG
  HUB --> RD
  HUB --> ES
  SA --> PG
  SA --> OR
  MG --> MO
  RD --> RE
  ES --> EL
```

```mermaid
flowchart LR
  Q["db_connect"] --> S["Named Session"]
  S --> R["Read Tools"]
  S --> W["Write Tools"]
  W --> C{"confirm=true or WHERE?"}
  C -->|yes| DB[("Database")]
  C -->|no| STOP["Refused"]
  R --> DB
```

---

## Supported Engines

| Kind | Engine | Connection URL Example |
|---|---|---|
| SQL | `postgresql` | `postgresql+psycopg://user:pass@localhost:5432/appdb` |
| SQL | `mysql` / `mariadb` | `mysql+pymysql://user:pass@localhost:3306/appdb` |
| SQL | `oracle` | `oracle+oracledb://user:pass@localhost:1521/?service_name=ORCLPDB` |
| SQL | `sqlserver` | `mssql+pymssql://user:pass@localhost:1433/appdb` |
| SQL | `sqlite` | `sqlite:///path/to/app.db` |
| NoSQL | `mongodb` | `mongodb://localhost:27017` |
| NoSQL | `redis` | `redis://localhost:6379/0` |
| NoSQL | `elasticsearch` | `http://localhost:9200` |

Oracle uses `python-oracledb` thin mode, so no Oracle Instant Client install is required. CockroachDB and Amazon Aurora PostgreSQL work with the `postgresql` engine.

---

## Project Layout

```text
db-mcp/
├── src/db_mcp/
│   ├── __init__.py    # Package version
│   ├── __main__.py    # `python -m db_mcp` entry point
│   ├── server.py      # FastMCP server, safety checks, and DB tools
│   └── db_client.py   # DbHub session manager and SQL/NoSQL adapters
├── .env.example
└── pyproject.toml
```

---

## Installation & Configuration

Requires **Python 3.10+** and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Pawangunjkar/db-mcp.git
cd db-mcp
uv sync
uv run db-mcp
```

### Cursor / Claude Desktop / Windsurf / Cline

```json
{
  "mcpServers": {
    "db": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/db-mcp", "db-mcp"],
      "env": {
        "DB_ENGINE": "postgresql",
        "DB_URL": "postgresql+psycopg://user:password@localhost:5432/appdb",
        "DB_ALLOW_WRITE": "true"
      }
    }
  }
}
```

### Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `DB_ENGINE` | unset | Optional auto-connect engine on startup (`postgresql`, `mysql`, `sqlite`, `oracle`, `sqlserver`, `mongodb`, `redis`, `elasticsearch`). |
| `DB_URL` | unset | Connection URL paired with `DB_ENGINE`. |
| `DB_ALLOW_WRITE` | `true` | Set to `false` to block all mutating operations. |

---

## Tools

- **Connection:** `db_connect`, `db_status`
- **Read tools:** `db_query`, `db_list_tables`, `db_describe_table`, `mongo_find`, `mongo_list_databases`, `mongo_list_collections`, `redis_get`, `redis_keys`, `es_search`
- **Write tools:** `db_insert`, `db_update`, `db_delete`, `db_execute`, `mongo_insert`, `mongo_update`, `mongo_delete`, `redis_set`, `redis_delete`, `es_index_document`, `es_delete_document`

`UPDATE` and `DELETE` require a `WHERE` clause. `DROP`, `TRUNCATE`, `ALTER`, Mongo deletes, Redis deletes, and Elasticsearch deletes require `confirm=true`.

---

## Author & License

**Pawan Gunjkar** — pawangunjkar@gmail.com · [GitHub](https://github.com/Pawangunjkar)

MIT License — see [LICENSE](LICENSE).
