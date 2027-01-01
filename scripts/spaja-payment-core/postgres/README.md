# SPAJA PAYMENT CORE: PostgreSQL 17 disposable reference

This is a test-only schema and function, **not** an application migration,
not a Supabase RPC installation, and not an authorization for real payments.
It must not be applied to an existing Supabase project. It uses synthetic
TEST/TEST2 assets and synthetic test owners. All amount inputs are canonical
unsigned integer strings, at most 30 digits. No credentials or production
connections are accepted by the test launcher.

## Run

Requirements: Docker, psql, Python 3, Bash. From this repository:

```bash
bash scripts/spaja-payment-core/postgres/run_disposable.sh
```

The script gets a disposable PostgreSQL 17 container bound to loopback port
55432, creates a new database inside that container, runs the suite, and
removes the container. It does not use an existing database, a provider API,
Supabase credentials, GitHub secrets or a deployment hook. The image may need
to be downloaded. Port collisions cause a failure rather than reuse.

## Acceptance suite

Ten integration tests cover balanced journal, 100 concurrent duplicate
requests, 20 concurrent competing requests, conflicting payload, owner
isolation, missing or cross-asset destination, rollback after a real database
overflow, exact large integer arithmetic, invalid inputs, and refusal of an
unprivileged role. All checks must actually run for a PostgreSQL PASS.

Evidence for this review revision:
- Python test file compilation: PASS.
- Shell launcher syntax: PASS.
- Existing SQLite sandbox regression tests: 9/9 PASS.
- PostgreSQL suite: BLOCKED (local Docker and psql unavailable); 0/10 executed.
- Existing draft PR had no recorded pull_request workflow runs at time of review.
- No Supabase project was modified. Neither linked project was verified to be
  an isolated test database. No production financial API was called.

Further steps after a genuine PostgreSQL PASS: review exact asset scale,
bind recipient and operation to server-verified identity and authorization,
evaluate service permissions and RLS, map to existing `novcanik` tables and
write a reviewed migration in a dedicated test environment. Do not expose
this function or enable real transactions merely because the reference passes.
