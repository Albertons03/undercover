# UnderCover Pilot Plan

## Purpose

Build the pilot described in `docs/SPEC.md`: a SQLite-backed claims queue, a FastAPI backend, the LangChain claim agent, and a responsive React dashboard for handlers.

The implementation stays within the pilot scope:

- The agent decides from the claim, policy, policy wording and claim history.
- The agent cannot access `data/evals/`, the claims manual or other evaluation answers.
- A handler must sign off payouts over $1,000.
- Decisions follow the policy wording; the agent explains its decision in two or three sentences and cites the relevant section.
- There is no sign-in, real payment, customer message or claims-manual feature.
- Automated tests use stubbed or fake models; no test calls a live LLM.

## Architecture decisions and assumptions

### Decisions

- SQLite is the source of truth for claims, decisions, execution events and payment records.
- Every backend operation has a stable `operation_id`, a one-line docstring and no optional inputs.
- Claim states are `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`. A referral is a `decided` claim with the distinct `refer` outcome; it is not automatically reprocessed.
- A structured decision has an `approve`, `decline` or `refer` outcome, a two- or three-sentence explanation and relevant policy section references. An approval includes the approved amount and a structured, itemized calculation: claimed and eligible amounts per item, relevant offsets, deductibles, benefit caps and final payout. Validate that the items and adjustments reconcile to the approved amount.
- The agent receives only explicitly allowlisted backend tools, never raw HTTP, database or filesystem access. Sign-off and payment operations are never LLM-callable tools. Application-side enforcement does not rely on prompt instructions.
- Minimize agent context using allowlisted fields: include claim facts, relevant documents, policy and claim history needed for decisions, but exclude unrelated contact details and other unnecessary customer PII. Claim documents may themselves contain identifying or medical information; retain what is needed to decide and avoid copying it into logs.
- Handler sign-off explicitly submits a `handler_id` selected from the existing handlers. This is a pilot simulation, not authenticated identity or authorization: anyone with access to the unauthenticated pilot can select a handler. Backend checks enforce workflow integrity, not proof of a person's identity.
- Store monetary amounts as integer US cents; convert seed and API amounts using exact decimal parsing, reject fractional cents and avoid floating-point arithmetic. The payment amount must exactly equal the persisted approved amount.
- No real payment provider is integrated. The pilot records a successful simulated payout.

### Deterministic simulated-payment workflow

- When a valid current run submits an approval of $1,000 or less, the backend persists the decision and invokes the separate payment operation with the persisted approved amount. In one SQLite transaction it records the simulated payment and marks the claim `decided`.
- When an approval exceeds $1,000, the backend persists the decision and sets `waiting_for_sign_off`, with no payment. A sign-off request supplies `handler_id`; the backend validates the handler and state, records the sign-off, invokes the separate payment operation with the persisted amount and marks the claim `decided` in one SQLite transaction.
- The separate payment operation accepts an amount but independently checks the persisted approval, exact amount, claim state and required sign-off. A database uniqueness constraint allows at most one payment per claim. Conflicts, invalid transitions or transaction failures leave no partial sign-off or payment.
- Decline and refer decisions transition directly to `decided` without payment. A failed run cannot pay, and a decided claim cannot run again automatically.
- Tool restrictions limit what the model can invoke; because the pilot has no authentication, they do not prevent an arbitrary direct API caller from impersonating a handler. Production identity and authorization are outside this pilot.

### Implementation process

After explicit approval, implement phases in order. For each phase, build with tests, check every criterion and fix failures, tick the verified checkboxes, update `docs/STATUS.md`, and make a local commit using the pre-commit hook. Never bypass checks or push. After the last phase, run `npm run check` and report results.

### Decisions requiring review

- The four previously open decisions are resolved above. Review the proposed workflow, execution limits and recovery below before approving implementation.

### Deferred

- Supabase, LangGraph, swarms, configuration versions, sign-in, AWS, AgentCore, Copilot chat and other later-course features are not part of this plan.

## Phase 1: Seed data and backend read operations

**Objective:** Turn the FastAPI health skeleton into the read-only data foundation for the pilot.

**Implementation scope:**

- Load `data/claims.json`, `data/policies.json`, `data/customers.json`, `data/plans.json`, `data/handlers.json`, `data/company.json` and `data/policy_wording.md` into SQLite.
- Preserve `data/evals/` outside the seed path and never expose evaluation routes or records.
- Add backend models and repositories for claims, policies, plans, customers, handlers, decisions and execution events.
- Add read operations for the claim queue, claim detail, policy wording, policy, customer claim history and handlers.
- Return minimal customer data to avoid unnecessary PII.
- Replace or preserve the existing health route.

**Expected components and files:**

- `backend/main.py`
- `backend/` models, repositories or service modules as needed
- `backend/tests/`
- `backend/seed.py` if a seed entry point is needed
- `package.json` only if a seed script or Node engine metadata is required

**Dependencies:** None. This phase establishes the baseline for every later phase.

**Security risks and mitigations:**

- Eval-answer leakage: the seed and all APIs omit `data/evals/`.
- PII exposure: customer detail responses include only fields needed for claims and exclude address, phone, email and date of birth.
- Policy and file isolation: the agent receives only backend responses; it is never given a data-directory path.

**Success criteria:**

- [x] `uv sync` succeeds on Python 3.12.
- [x] `uv run -m backend.seed` creates or resets the SQLite pilot data.
- [x] `GET /api/health` remains `{"status":"ok"}`.
- [x] `GET` operations return the 25 queue claims and relevant policy, policy wording and claim-history data.
- [x] API detail responses exclude evaluation decisions and held-out claims; structured customer fields exclude email, phone, address and date of birth without discarding relevant claim documents.
- [x] Unit tests cover seed loading, query behavior and PII filtering.
- [x] Integration tests use the FastAPI `TestClient` and verify representative API payloads.
- [x] No test or implementation module imports or traverses `data/evals/`.
- [x] `uv run ruff format --check`, `uv run ruff check`, `pyright`, and `uv run pytest -q` pass with at least 80% backend and agent coverage.

**Specific validation commands and expected results:**

- [x] `uv sync`: dependencies install successfully.
- [x] `uv run -m backend.seed`: SQLite is initialized with the 25 development queue claims and no evaluation records.
- [x] `npm run check:python`: all Python checks pass with 98.41% project-wide coverage. The user approved this substitute because the backend-only command counts untested agent files in the global threshold.
- [x] `GET http://localhost:8000/api/health`: HTTP 200 and `{"status":"ok"}`.
- [x] `GET http://localhost:8000/api/claims`: HTTP 200 and a JSON list containing `CLM-1001` through `CLM-1025`.
- [x] `GET http://localhost:8000/api/claims/CLM-1001`: HTTP 200 and includes the claim, policy summary, policy wording reference and claim history, without unnecessary customer fields.

## Phase 2: Claim state and payout safety

**Objective:** Add backend-enforced state transitions and prevent unauthorized or duplicate payouts.

**Implementation scope:**

- Add state transitions for `waiting`, `in_progress`, `waiting_for_sign_off` and `decided`.
- Add operations to record an agent decision and sign off with an explicit `handler_id`.
- Add a separate payment operation that accepts the payout amount.
- Read the `$1,000` approval limit from `data/company.json` or SQLite settings.
- Implement the deterministic payment workflow above, with transactional state changes, a database uniqueness constraint on payments per claim, and exact comparison with the persisted approval.
- Store monetary amounts in integer cents, using exact decimal parsing at input boundaries.
- Store the approving handler and payment status.
- Return clear validation errors for invalid claims, invalid amounts, missing sign-off and already-paid claims.

**Expected components and files:**

- `backend/main.py`
- Backend state/payment repositories or service modules
- `backend/tests/test_claim_state.py`
- `backend/tests/test_payments.py`

**Dependencies:** Requires the data and read operations from Phase 1.

**Security risks and mitigations:**

- Agent payment bypass: the agent may propose approval but cannot mark the payment paid unless the backend applies sign-off rules.
- Duplicate payment: enforce a database unique constraint and atomic transactions, including concurrent requests.
- Invalid sign-off: require an existing handler and reject sign-off for claims not awaiting sign-off.
- Amount tampering: reject negative amounts, fractional cents and any amount unequal to the persisted approved amount.

**Success criteria:**

- [x] An approved payout of exactly $1,000 automatically records one simulated payment and becomes `decided` without sign-off.
- [x] An approved payout of $1,000.01 moves to `waiting_for_sign_off` with no payment; valid sign-off automatically records one payment and becomes `decided`.
- [x] Direct repeated calls to the payment operation return a conflict or idempotent already-paid response and never create a second payment.
- [x] Concurrent payment and sign-off attempts result in exactly one payment and no partial state, enforced by the database.
- [x] The payment operation rejects amounts both below and above the persisted approved amount, including fractional cents.
- [x] Invalid handler, invalid state and invalid amount responses use clear HTTP status codes and no payment occurs.
- [x] Declined and referred claims become `decided`, cannot be paid and cannot be automatically reprocessed.
- [x] The payment operation is separate from the agent decision operation.
- [x] Unit tests cover exact cents, threshold boundaries, sign-off, duplicate, invalid state and invalid amount cases.
- [x] Integration tests use `TestClient` and isolated SQLite databases to verify transactional transitions, concurrent payment/sign-off requests and payment persistence.

**Specific validation commands and expected results:**

- [x] `uv run pytest backend/tests/test_payments.py backend/tests/test_claim_state.py -q`: all focused tests pass.
- [x] Focused integration tests create a valid approved-over-limit fixture, attempt direct payment before sign-off and assert HTTP 409 with no payment; sign-off then produces exactly one matching payment.
- [x] Threshold tests assert automatic payment at $1,000 and a hold at $1,000.01; concurrent requests and mismatched amounts leave at most one exact payment.

## Phase 3: Restricted claim-agent integration

**Objective:** Replace the health-check agent with the UnderCover Agent and a structured, backend-only decision flow.

**Implementation scope:**

- Use LangChain `create_agent` on OpenRouter.
- Preserve `run(claim_id, thread_id, llm=None)` and the `MODEL_NAME` default behavior.
- Give the agent only authorized tools for backend read operations and agent decision submission.
- Never register sign-off or payment as LLM-callable tools; reject unknown tool names before dispatch independently of prompt instructions.
- The agent must never receive evaluation files or direct filesystem access.
- Use a structured Pydantic result or equivalent schema for `approve`, `decline` or `refer` and the itemized calculation defined above.
- Include two or three sentence explanation text and the relevant policy section.
- Pass low reasoning effort with the default model, unless `MODEL_NAME` overrides it.
- Build model context from allowlisted fields, stripping unnecessary contact details and secrets while preserving claim evidence needed for decisions.
- Bound each run to at most 20 agent iterations and 120 seconds; handle failure safely in this phase and add persistent restart and stale-run recovery in Phase 4.
- Before introducing agent tests, inject fake models and install the scoped provider-network guards described in Phase 6, including for any test-launched backend.

**Expected components and files:**

- `agent/main.py`
- `agent/tests/test_agent.py`
- Backend agent-authorized operations
- Agent instruction or prompt module if needed
- No changes to evaluation data

**Dependencies:** Requires backend read operations and payment/state operations from Phases 1 and 2.

**Security risks and mitigations:**

- Prompt injection: treat claim content and documents as untrusted evidence, not instructions. A prompt helps but cannot guarantee model compliance.
- Tool overreach: enforce a fixed tool allowlist in application code and reject unknown tools, independent of model behavior; never expose raw HTTP, database, file, sign-off or payment tools.
- Unstructured output: validate structured output before recording a decision.
- Payout bypass: agent tools cannot call the payment operation; backend sign-off remains mandatory.
- Evaluation leakage: no agent tool or prompt can reference `data/evals/`.

**Success criteria:**

- [x] `run()` accepts a claim id and thread id and is callable with a stub LLM.
- [x] The default model remains `openai/gpt-6-luna` and `MODEL_NAME` overrides it.
- [x] Agent tool calls are limited to authorized claim, policy, history and decision operations.
- [x] Structured output accepts only `approve`, `decline` or `refer`.
- [x] Approvals include a non-negative payout, a reconciled itemized calculation in exact cents and policy references.
- [x] Declines and referrals include the reason, relevant policy reference and any missing-information basis.
- [x] The explanation is two or three sentences.
- [x] Unit tests inspect tool registration, model context and backend requests to verify no sign-off, payment, evaluation data or unnecessary PII is exposed.
- [x] A stubbed adversarial tool request and prompt-injection-style claim cannot cause an unregistered operation to execute; the test does not claim to prove immunity to prompt injection.
- [x] A looping or stalled stub reaches the iteration or time limit and fails without recording a decision or payment; use a controlled clock or timeout in tests.
- [x] Integration tests run the agent with `GenericFakeChatModel` or an equivalent stub and `TestClient`.

**Specific validation commands and expected results:**

- [x] `uv run pytest agent/tests/test_agent.py -q`: stubbed tests pass without network calls.
- [x] `uv run pytest agent/tests -q --cov=agent --cov-report=term-missing`: at least 80% coverage.
- [x] Stub model test: valid approve payload is submitted through the backend and a state transition is persisted.
- [x] Stub model test: malformed model output is rejected and the claim is left safe rather than paying or deciding.
- [x] `uv run ruff format --check`, `uv run ruff check`, and `pyright`: pass.

## Phase 4: Agent execution observability and instructions

**Objective:** Make work visible to handlers and expose agent instructions read-only.

**Implementation scope:**

- Record agent execution events for start, tool call, tool result, structured decision and completion or error.
- Store event timestamps, operation name and outcome; do not record secrets or full customer PII.
- Add read operations for a claim's execution timeline and agent instructions.
- Start work through a backend operation that atomically claims a `waiting` claim, assigns a unique run id and records its deadline. The agent retrieves its instructions through the backend API.
- Enforce the 20-iteration and 120-second limits. On a model or tool failure, timeout or limit, record a sanitized error and atomically return the claim to `waiting` for an explicit retry, provided that run is still current and no decision was committed.
- On backend restart or before a new start, recover expired `in_progress` runs in a transaction: mark the run failed, return the undecided claim to `waiting` and invalidate its run id. No automatic retry is required.
- Require the current run id on decision and event writes; atomically reject stale, expired or superseded runs so delayed results cannot overwrite a newer decision or trigger payment.
- Add clear backend error responses for model unavailable, malformed output and tool failures.
- Classify provider invocation, graph tool execution, structured-output, execution-limit and decision-submission failures; log only allowlisted exception names, a bounded exception chain and numeric HTTP status, never exception messages or model content.
- Prevent stale or repeated runs from overriding a decided or already-recorded claim.

**Expected components and files:**

- Backend execution-event models and repositories
- `backend/tests/test_observability.py`
- `agent/main.py`
- `agent/tests/test_agent.py`
- Instruction storage or a read-only instruction endpoint

**Dependencies:** Requires backend claim operations and the agent integration from Phases 1 through 3.

**Security risks and mitigations:**

- Sensitive data in event and server logs: allowlist event metadata and safe error codes; exclude raw prompts, tool payloads, claim documents, personal details, credentials and model output. Protect context separately with field filtering.
- Duplicate or stale decisions: atomically compare the run id and status on each write, and reject terminal claims and late results.
- Instruction exposure: instructions are read-only in the API and dashboard; no instruction-update endpoint exists.
- Error leakage: return user-safe errors while retaining diagnostic detail only in server logs.

**Success criteria:**

- [x] A running stub agent produces ordered events for start, backend tool calls, decision and completion.
- [x] The execution timeline contains no API keys, customer addresses, evaluation answers or raw secrets.
- [x] The instructions endpoint returns read-only text and exposes no file or write operation.
- [x] A second run cannot override a decided claim, including a referral.
- [x] A malformed model response, tool failure, iteration limit or timeout before decision commit records a sanitized error and returns an undecided claim to `waiting` without payment; a committed decision is never rolled back by a later reporting error.
- [x] Model invocation, graph tool execution, structured-output validation, execution limits and backend decision submission failures are separately classified in sanitized logs and execution events, without logging exception messages, prompts, model output, secrets or customer data.
- [x] Tests simulate an expired run and restart recovery, then submit its late decision after a new run starts; the stale write is rejected and cannot pay or overwrite the new run.
- [x] Concurrent start requests admit only one active run; subsequent failed or completed runs leave no claim stuck in progress.
- [x] API unit and integration tests cover success, model failure, tool failure, timeout, restart recovery and stale-run prevention.
- [x] Execution events remain visible after a successful or failed run.

**Specific validation commands and expected results:**

- [x] `uv run pytest backend/tests/test_observability.py agent/tests/test_agent.py -q`: all tests pass.
- [x] Stub agent run: timeline has a sequence of start, tool, decision and complete events.
- [x] Stub agent with malformed output: timeline ends in error and claim state is not decided or paid.
- [x] Fake model invocation, malformed structured output and backend decision rejection tests verify distinct safe failure codes, retryable claim state, no decision/payment, and absence of sensitive markers from logs/events.
- [x] Offline fake model and tool failures, multiple structured outputs and graph limits verify distinct classifications; exception chains are allowlisted, bounded and cycle-safe, and HTTP status is numeric.
- [x] `GET http://localhost:8000/api/claims/CLM-1001/execution`: HTTP 200 and ordered events.
- [x] `GET http://localhost:8000/api/agent/instructions`: HTTP 200 and read-only instructional text.

## Phase 5: Handler dashboard

**Objective:** Build the claims queue, claim detail, execution timeline and read-only instructions in the React dashboard.

**Implementation scope:**

- Replace the health page with a dark-default UnderCover enterprise dashboard using [docs/BRAND.md](./BRAND.md).
- Add an accessible toggle for optional light mode using the documented colors and contrast requirements.
- Add queue states and filters for waiting, in progress, waiting for sign-off and decided.
- Add full claim detail, policy and policy wording summary, agent decision, payout, explanation and policy reference.
- Add a step-by-step execution timeline.
- Add read-only agent instructions.
- Add a pilot handler selector and sign-off action for waiting-for-sign-off claims.
- Provide an explicit action to start a waiting claim and retry a failed run; display its safe error and current progress.
- Add loading, empty and error states.
- Keep all money values in US dollars and format with two decimals.

**Expected components and files:**

- `dashboard/src/`
- `dashboard/src/*.test.tsx`
- `e2e/*.spec.ts`
- Shared dashboard API and type modules if needed
- `dashboard/vite.config.ts` only if API proxy configuration is required

**Dependencies:** Requires backend APIs and state transitions from Phases 1 through 4.

**Security risks and mitigations:**

- PII overexposure: render only backend-approved fields.
- Handler selection is not authentication: label it as a pilot simulation. Backend checks enforce the selected handler and claim state, but cannot verify the user's identity.
- User confusion: sign-off states and duplicate-payment prevention use clear labels and server-confirmed responses.
- Accessibility: status and errors must not rely on color alone.

**Success criteria:**

- [x] Dark mode uses the configured colors, Inter and JetBrains Mono.
- [x] The light-mode toggle switches both ways, is keyboard accessible and maintains accessible contrast in both themes.
- [x] The queue shows all claims and their current states.
- [x] Claim detail shows claim text, documents, policy, history summary, decision and payout.
- [x] Waiting-for-sign-off claims show an explicit sign-off action and handler selector.
- [x] The dashboard labels handler selection as unauthenticated pilot simulation and shows actionable errors without claiming authenticated authorization.
- [x] Starting or retrying a waiting claim shows progress and the resulting decision or safe error; decided referrals cannot be restarted automatically.
- [x] The execution timeline is readable and updates after agent work.
- [x] Agent instructions are displayed read-only.
- [x] The layout is responsive and keyboard accessible.
- [x] Vitest component tests cover loading, queue, detail, theme toggle, sign-off and error states.
- [x] Playwright end-to-end tests cover the queue, both themes, representative claim workflow and sign-off.
- [x] Status indicators meet requested contrast and are paired with text or icons.

**Specific validation commands and expected results:**

- [x] `npm run dev`: backend starts on port 8000 and dashboard starts through Vite.
- [x] `npm run check:ts`: Prettier, ESLint, strict TypeScript and Vitest coverage pass with at least 80% coverage.
- [x] `npx playwright test claims.spec.ts`: representative queue and claim tests pass.
- [x] Browser check at `http://localhost:5173`: dark enterprise theme is visible, the queue loads, the claim detail opens, instructions are read-only and a sign-off action appears only for the waiting-for-sign-off state.
- [x] Browser check at desktop and mobile widths in both themes: no clipped core controls, accessible contrast and no status-only color cues.

## Phase 6: End-to-end verification and quality gate

**Objective:** Verify the pilot as a complete system and preserve all repository quality requirements.

**Implementation scope:**

- Run the backend, agent, dashboard and Playwright tests together.
- Seed known pilot data and stub all LLM calls.
- Inject fake models in agent tests and the separately launched browser backend. Use scoped Python and Node network guards and a deny-only browser proxy, and test that common non-test network requests are blocked. These application-level guards are not an OS-enforced network boundary.
- Verify representative approve, decline, refer and sign-off workflows.
- Continue updating `docs/STATUS.md` and ticking verified criteria after each phase, then commit that phase locally as required by `docs/PROCESS.md`.
- Resolve any failures without reducing coverage or disabling checks.

**Expected components and files:**

- `backend/tests/`
- `agent/tests/`
- `dashboard/src/*.test.tsx`
- `e2e/*.spec.ts`
- `docs/STATUS.md`
- `docs/PLAN.md` status checkboxes

**Dependencies:** Requires all implementation phases 1 through 5.

**Security risks and mitigations:**

- Test data and evaluation answers may mix: tests use only `data/claims.json` and other queue data; no test reads `data/evals/`.
- Live model calls may add cost or nondeterminism: all automated agent tests inject fake or stub models.
- Real payment providers could be invoked accidentally: no provider is configured in the pilot and payment remains a recorded simulation.
- A green suite may hide a payment bypass: include explicit direct API tests for every over-limit and duplicate-payment case.
- Correctness is not decision quality: stubbed tests verify contracts, workflow, safety and display, but do not establish claim-decision accuracy. Future decision-quality evaluation against handler answers is separate, subject to permission, and outside this implementation; never expose those answers to the agent.

**Success criteria:**

- [x] `npm run check` passes end to end after confirming ports 8000 and 5173 are available.
- [x] Python `ruff` formatting and lint, `pyright`, pytest and 80% coverage pass.
- [x] TypeScript Prettier, ESLint, strict `tsc`, Vitest and 80% coverage pass.
- [x] Playwright Chromium tests pass.
- [x] Python tests reject an omitted model stub, while scoped Node and browser guards block the tested non-test network requests. These guards do not isolate arbitrary native code or subprocesses.
- [x] No evaluation, held-out or security-answer file is read during tests.
- [x] Browser validation confirms queue, detail, timeline, instructions and sign-off behavior.
- [x] Direct API and concurrent integration tests prove an over-limit payment is blocked until sign-off, the amount must exactly match, and only one payment is recorded.
- [x] Tests demonstrate expired-run recovery and rejection of a stale decision without payment or overwrite.
- [x] The final report distinguishes software correctness from unmeasured AI decision quality.
- [x] `docs/STATUS.md` reports the implemented pilot accurately.
- [x] Every completed phase checkbox in this plan is checked.

**Specific validation commands and expected results:**

- [ ] `uv sync`: not repeated in Phase 6 because no dependencies needed installation; it succeeded in Phase 1. `uv sync --check --offline` confirms the environment is current.
- [ ] `npm install`: not repeated because no dependencies needed installation. `npm ls --depth=0` confirms the installed direct dependencies.
- [x] `node --version`: `v24.22.3`.
- [x] `npm run dev`: one backend and dashboard process starts and remains healthy.
- [x] `npm run check`: every Python and TypeScript check, coverage threshold and Playwright test passes.
- [x] `git --no-pager diff --stat`: implementation changes are limited to pilot components and the related status/plan documentation.
- [x] Browser and API smoke checks: approve-under-limit, decline, refer, over-limit sign-off and duplicate-payment workflows behave as defined.

## Final hardening

- [x] Validate each approved calculation item against a distinct persisted claim item and its full claimed amount before recording a decision or simulated payment. Reject invented, duplicated and inflated items; preserve legitimate repeated source items.
- [x] Verify that an agent submission with an ungrounded calculation fails safely, returns the claim to waiting and records no decision or payment.
- [x] Add scoped Node and browser network controls, allow required local test traffic and verify denied requests against a separate local test server. Per the approved limitation, these controls are not OS-enforced isolation and cannot contain arbitrary native code or subprocesses.
- [x] Retry transient dashboard polling failures up to three times with bounded backoff, then leave manual retry available.
- [x] Include the validated opaque run UUID in sanitized diagnostic logs without customer content or raw errors.
- [x] Review the previously approved brand and Node version documentation changes.
- [x] `npm run check`: Python, TypeScript, coverage and browser checks pass with isolated test data.
