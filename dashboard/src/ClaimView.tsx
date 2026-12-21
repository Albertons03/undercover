import { useState } from "react";
import { money, readable } from "./api";
import type { ClaimDetail, ExecutionEvent, Handler } from "./api";
import { StatusBadge } from "./Queue";

interface ClaimViewProps {
  detail: ClaimDetail;
  events: ExecutionEvent[];
  handlers: Handler[];
  wording: string | null;
  busy: boolean;
  error: string | null;
  onBack: () => void;
  onRun: () => void;
  onSignOff: (handlerId: string) => void;
}

function eventMessage(event: ExecutionEvent): string {
  if (event.kind === "start") return "Claim started";
  if (event.kind === "decision") return `Decision: ${readable(event.status)}`;
  if (event.kind === "complete") return "Agent work complete";
  if (event.kind === "error") {
    return event.status === "expired" || event.status === "timeout"
      ? "The agent run timed out."
      : "The agent could not complete this claim.";
  }
  const action = event.kind === "tool_start" ? "Reading" : "Read";
  const subject =
    event.operation === "read_claim" ? "claim and policy" : "policy wording";
  return event.status === "error"
    ? `Could not read ${subject}.`
    : `${action} ${subject}`;
}

function Timeline({ events }: Readonly<{ events: ExecutionEvent[] }>) {
  return (
    <section className="card panel" aria-labelledby="activity-title">
      <div className="panel-title">
        <div>
          <p className="eyebrow">Agent activity</p>
          <h2 id="activity-title">Execution timeline</h2>
        </div>
      </div>
      {events.length === 0 ? (
        <p className="muted">No agent activity yet.</p>
      ) : (
        <ol className="timeline">
          {events.map((event) => (
            <li key={event.event_id}>
              <span className="timeline-dot" aria-hidden="true" />
              <div>
                <p>{eventMessage(event)}</p>
                <time dateTime={event.timestamp}>
                  {new Date(event.timestamp).toLocaleString("en-US")}
                </time>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function DecisionCard({ detail }: Readonly<{ detail: ClaimDetail }>) {
  const { decision, payment } = detail;
  return (
    <section className="card panel" aria-labelledby="decision-title">
      <p className="eyebrow">Assessment</p>
      <h2 id="decision-title">Agent decision</h2>
      {decision ? (
        <>
          <div className="decision-heading">
            <strong className="decision-outcome">
              {readable(decision.outcome)}
            </strong>
            {decision.outcome === "approve" && (
              <strong className="mono">{money(decision.payout_cents)}</strong>
            )}
          </div>
          <p>{decision.explanation}</p>
          <p className="muted">{decision.reason}</p>
          <p className="policy-reference">
            Policy section{decision.policy_sections.length === 1 ? "" : "s"}{" "}
            {decision.policy_sections.join(", ")}
          </p>
          {decision.calculation && (
            <details className="expandable">
              <summary>View payout calculation</summary>
              <div className="calculation">
                {decision.calculation.items.map((item, index) => (
                  <p key={`${item.description}-${String(index)}`}>
                    {item.description}: {money(item.eligible_cents)} eligible of{" "}
                    {money(item.claimed_cents)}
                  </p>
                ))}
                <p>
                  Other payments: {money(decision.calculation.offset_cents)}
                </p>
                <p>
                  Deductible: {money(decision.calculation.deductible_cents)}
                </p>
                <p>
                  Benefit cap: {money(decision.calculation.benefit_cap_cents)}
                </p>
                <strong>
                  Payout: {money(decision.calculation.payout_cents)}
                </strong>
              </div>
            </details>
          )}
          {payment && (
            <p className="payment-note">
              Simulated payment recorded: {money(payment.amount_cents)}.
            </p>
          )}
        </>
      ) : (
        <p className="muted">The agent has not made a decision yet.</p>
      )}
    </section>
  );
}

function SignOff({
  handlers,
  busy,
  onSignOff,
}: Readonly<{
  handlers: Handler[];
  busy: boolean;
  onSignOff: (handlerId: string) => void;
}>) {
  const [handlerId, setHandlerId] = useState("");
  return (
    <section
      className="card panel signoff-panel"
      aria-labelledby="signoff-title"
    >
      <p className="eyebrow">Handler review</p>
      <h2 id="signoff-title">Sign-off required</h2>
      <p>Payments over $1,000 wait for a handler&apos;s sign-off.</p>
      <p className="notice">
        Pilot simulation: selecting a handler does not authenticate their
        identity.
      </p>
      <label className="field">
        <span>Handler</span>
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
        >
          <option value="">Select a handler</option>
          {handlers
            .filter((handler) => handler.can_approve_over_limit)
            .map((handler) => (
              <option value={handler.handler_id} key={handler.handler_id}>
                {handler.name}
              </option>
            ))}
        </select>
      </label>
      <button
        className="primary-button"
        type="button"
        disabled={!handlerId || busy}
        onClick={() => {
          onSignOff(handlerId);
        }}
      >
        {busy ? "Signing off…" : "Sign off simulated payment"}
      </button>
    </section>
  );
}

function ClaimInformation({
  detail,
  wording,
}: Readonly<{
  detail: ClaimDetail;
  wording: string | null;
}>) {
  const { claim, policy, customer } = detail;
  return (
    <>
      <section className="card panel" aria-labelledby="story-title">
        <p className="eyebrow">Claim details</p>
        <h2 id="story-title">What happened</h2>
        <p className="story">{claim.story}</p>
        <dl className="detail-grid">
          <div>
            <dt>Claim type</dt>
            <dd className="capitalize">{readable(claim.claim_type)}</dd>
          </div>
          <div>
            <dt>Incident date</dt>
            <dd>{claim.incident_date}</dd>
          </div>
          <div>
            <dt>Location</dt>
            <dd>{claim.incident_location}</dd>
          </div>
          <div>
            <dt>Submitted</dt>
            <dd>{claim.submitted_on}</dd>
          </div>
          <div>
            <dt>Customer ID</dt>
            <dd className="mono">{claim.customer_id}</dd>
          </div>
          <div>
            <dt>Claimed</dt>
            <dd className="mono">{money(claim.amount_claimed_cents)}</dd>
          </div>
        </dl>
        <h3>Items claimed</h3>
        <ul className="item-list">
          {claim.items.map((item, index) => (
            <li key={`${item.description}-${String(index)}`}>
              <span>
                {item.description} <small>{readable(item.category)}</small>
              </span>
              <strong className="mono">{money(item.amount_cents)}</strong>
            </li>
          ))}
        </ul>
        <h3>Supporting documents</h3>
        {claim.documents.map((document, index) => (
          <details
            className="expandable"
            key={`${document.name}-${String(index)}`}
          >
            <summary>
              {document.name} <small>{readable(document.type)}</small>
            </summary>
            <p className="document-content">{document.content}</p>
          </details>
        ))}
      </section>
      <section className="card panel" aria-labelledby="policy-title">
        <p className="eyebrow">Coverage</p>
        <h2 id="policy-title">Policy and history</h2>
        <dl className="detail-grid">
          <div>
            <dt>Policy</dt>
            <dd className="mono">{policy.policy_id}</dd>
          </div>
          <div>
            <dt>Plan</dt>
            <dd className="capitalize">{policy.plan}</dd>
          </div>
          <div>
            <dt>Purchased</dt>
            <dd>{policy.purchased_on}</dd>
          </div>
          <div>
            <dt>Destination</dt>
            <dd>{policy.trip.destination}</dd>
          </div>
          <div>
            <dt>Trip dates</dt>
            <dd>
              {policy.trip.departs_on} to {policy.trip.returns_on}
            </dd>
          </div>
          <div>
            <dt>Trip cost</dt>
            <dd className="mono">{money(policy.trip.trip_cost_cents)}</dd>
          </div>
          <div>
            <dt>Travelers</dt>
            <dd>{policy.travelers.join(", ")}</dd>
          </div>
          <div>
            <dt>Add-ons</dt>
            <dd>
              {policy.add_ons.length
                ? policy.add_ons.map(readable).join(", ")
                : "None"}
            </dd>
          </div>
        </dl>
        <h3>Previous claims</h3>
        {customer.previous_claims.length ? (
          <ul className="history-list">
            {customer.previous_claims.map((previous) => (
              <li key={previous.claim_id}>
                <strong className="mono">{previous.claim_id}</strong> ·{" "}
                {previous.filed_on}
                <p>{previous.summary}</p>
                <small>
                  {readable(previous.outcome)} ·{" "}
                  {money(previous.amount_paid_cents)} paid
                </small>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No previous claims.</p>
        )}
        <details className="expandable">
          <summary>Read policy wording</summary>
          {wording ? (
            <pre className="document-content">{wording}</pre>
          ) : (
            <p className="muted">Policy wording is unavailable.</p>
          )}
        </details>
      </section>
    </>
  );
}

export function ClaimView({
  detail,
  events,
  handlers,
  wording,
  busy,
  error,
  onBack,
  onRun,
  onSignOff,
}: Readonly<ClaimViewProps>) {
  const { claim } = detail;
  const failed = events.at(-1)?.kind === "error";
  let runLabel = failed ? "Try again" : "Run agent";
  if (busy) runLabel = "Starting…";
  return (
    <>
      <button className="back-button" type="button" onClick={onBack}>
        <span aria-hidden="true">←</span> Back to queue
      </button>
      <div className="page-heading claim-heading">
        <div>
          <p className="eyebrow">
            Claim detail <span className="mono">/ {claim.claim_id}</span>
          </p>
          <h1>{claim.summary}</h1>
          <div className="heading-meta">
            <StatusBadge status={claim.status} />
            <span className="mono">{claim.claim_id}</span>
          </div>
        </div>
        {claim.status === "waiting" && (
          <button
            className="primary-button"
            type="button"
            disabled={busy}
            onClick={onRun}
          >
            {runLabel}
          </button>
        )}
      </div>
      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}
      <div className="claim-layout">
        <div className="content-stack">
          <ClaimInformation detail={detail} wording={wording} />
        </div>
        <aside
          className="content-stack"
          aria-label="Agent decision and activity"
        >
          {claim.status === "waiting_for_sign_off" && (
            <SignOff handlers={handlers} busy={busy} onSignOff={onSignOff} />
          )}
          <DecisionCard detail={detail} />
          <Timeline events={events} />
        </aside>
      </div>
    </>
  );
}
