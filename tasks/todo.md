# SQLite -> shared PostgreSQL
- [x] Code: config, db, schema, repository, dashboard loaders
- [x] Deps, Docker compose, env, docs
- [x] Create `moc` database in ../postgres
- [x] Verify: sync writes, dashboard reads, container connects

## Review
Sync writes, repeat runs and rollback verified on a temporary database; container connects. Dashboard pages 6 and 8 need more data than the test sample.
