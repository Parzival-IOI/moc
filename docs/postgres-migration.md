---
tags: [database, decision, postgres, moc-registry]
date: 2026-12-26
project: moc-registry
status: accepted
---

# Decision: SQLite to shared PostgreSQL

Part of [[moc-registry-fetcher]]. Supersedes the SQLite references there, in
[[database-schema]] and in [[fetch-strategy-and-rate-limiting]].

**Context:** `../postgres` runs one PostgreSQL server for every app on this machine.

**Decision:** database and user `moc` on that server, accessed with psycopg 3.
Settings are `MOC_DB_HOST`, `MOC_DB_PORT`, `MOC_DB_NAME`, `MOC_DB_PASSWORD`.
The server is published on `127.0.0.1:5432` so `uv run` and the dashboard can reach it.

**Consequences:** Postgres must be running for syncs and the dashboard. Timestamps
stay ISO-8601 `TEXT`, so comparison and parsing logic is unchanged. No data was
migrated: `data/moc.db` was empty.

**Alternative considered:** SQLAlchemy to support both databases; not needed.
