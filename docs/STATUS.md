# Status

Phases 1 and 2 of the pilot are complete:

- `backend/`: SQLite seeding and read-only routes for the queue, claim details, policy wording and handlers; the health route remains available.
- The backend records structured decisions, enforces sign-off above $1,000 and records exactly one simulated payment in integer cents. Handler selection is not authenticated.
- Customer contact details are excluded from the customer record returned by the API.
- `agent/`, `dashboard/` and `e2e/` remain the hello-world skeleton.

Run `uv run -m backend.seed` once to initialize the local database, then `npm run dev`. Seeding resets the pilot queue and its decisions, payments and events. Set `UNDERCOVER_DB_PATH` to use a different SQLite file.
