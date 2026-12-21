# Status

The six-phase pilot and focused hardening are implemented. The full `npm run check` passes: 44 Python tests (98.31% coverage), 8 dashboard tests (92.71% statement coverage) and 4 Playwright tests.

- `backend/`: SQLite seeding and read-only routes for the queue, claim details, policy wording and handlers; the health route remains available.
- The backend validates approved calculation items against distinct persisted claim items and exact claimed amounts, enforces sign-off above $1,000 and records exactly one simulated payment in integer cents. Handler selection is not authenticated.
- Customer contact details are excluded from the customer record returned by the API.
- `agent/`: the claim agent uses OpenRouter, backend-only evidence, a restricted read-tool set and validated structured decisions. Automated tests use stub models.
- The backend starts bounded agent runs, exposes a sanitized execution timeline and recovers expired runs. Run IDs fence off stale decisions and events; the run deadline includes evidence preparation. Failures distinguish model invocation, graph tool execution, structured-output validation, execution limits and decision submission. Diagnostic logs include a validated opaque run ID, safe stages, allowlisted exception names, bounded chains and numeric HTTP status when available; unidentified graph failures remain generic.
- `dashboard/`: responsive claims queue, detail, execution timeline, read-only instructions, light/dark themes and simulated handler sign-off. Polling retries transient failures up to three times. Inter and JetBrains Mono are bundled with their licenses.

Run `uv run -m backend.seed` once to initialize the local database, then `npm run dev` and open `http://localhost:5173`. Seeding resets the pilot queue and its decisions, payments and events. Set `UNDERCOVER_DB_PATH` to use a different SQLite file. Set `OPENROUTER_API_KEY` in `.env` for real agent runs; `MODEL_NAME` optionally selects a different model.

Run `npm run check` for Python, TypeScript and browser tests. Browser tests require ports 8000, 5173 and 5188 and use an isolated database. Scoped network guards and a deny-only browser proxy block tested non-test traffic, but are not an OS-enforced sandbox and do not contain arbitrary native code or subprocesses. Tests use stub models and never evaluate decision quality. Handler selection is an unauthenticated pilot simulation; payments are simulated, and prompt injection remains a risk.
