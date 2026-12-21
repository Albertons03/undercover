# Status

Phases 1 through 5 of the pilot are complete:

- `backend/`: SQLite seeding and read-only routes for the queue, claim details, policy wording and handlers; the health route remains available.
- The backend records structured decisions, enforces sign-off above $1,000 and records exactly one simulated payment in integer cents. Handler selection is not authenticated.
- Customer contact details are excluded from the customer record returned by the API.
- `agent/`: the claim agent uses OpenRouter, backend-only evidence, a restricted read-tool set and validated structured decisions. Automated tests use stub models and block remote network calls.
- The backend starts bounded agent runs, exposes a sanitized execution timeline and recovers expired runs. Run IDs fence off stale decisions and events; the run deadline includes evidence preparation.
- `dashboard/`: responsive claims queue, detail, execution timeline, read-only instructions, light/dark themes and simulated handler sign-off. Inter and JetBrains Mono are bundled with their licenses; browser tests use an isolated, network-guarded backend.

Run `uv run -m backend.seed` once to initialize the local database, then `npm run dev`. Seeding resets the pilot queue and its decisions, payments and events. Set `UNDERCOVER_DB_PATH` to use a different SQLite file.
