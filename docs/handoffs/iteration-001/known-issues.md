# Iteration 001 — Known Issues & Blockers

1. **PostgreSQL 18 / Docker not installed:** Live DB migrations, `erp_auth.*` SQL functions, and DB-layer tests `SEC-01`–`SEC-35` cannot execute yet. Product Owner approval is required before installing PostgreSQL 18 or Docker Desktop.
2. **Python 3.14 not installed:** Local venv remains on Python `3.12.10` (pending separate approval).
3. **`argon2-cffi` defaults in production:** Production Argon2id params (`memory_cost=65536, time_cost=3, parallelism=2`) are set as defaults in `hash_password`, while unit tests use lighter params (`8192, 1, 1`) for fast runs on the Intel i3-5005U laptop. Benchmark production params on target ECS Fargate sizing later.
4. **No HTTP/FastAPI layer yet:** `SecuritySettings`, `validation.py`, `security.py`, and `policy.py` are pure-Python building blocks ready to be wired into FastAPI once the DB layer lands.
