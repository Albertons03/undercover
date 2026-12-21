# Status

Phase 1 of the pilot is complete:

- `backend/`: SQLite seeding and read-only routes for the queue, claim details, policy wording and handlers; the health route remains available.
- Customer contact details are excluded from the customer record returned by the API.
- `agent/`, `dashboard/` and `e2e/` remain the hello-world skeleton.

Run `uv run -m backend.seed` once to initialize the local database, then `npm run dev`. Seeding resets the pilot queue and its decisions, payments and events. Set `UNDERCOVER_DB_PATH` to use a different SQLite file.
