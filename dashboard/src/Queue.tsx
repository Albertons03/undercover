import { useState } from "react";
import { readable, statusLabel } from "./api";
import type { ClaimStatus, ClaimSummary } from "./api";

interface QueueProps {
  claims: ClaimSummary[];
  onSelect: (claimId: string) => void;
}

const statuses: ClaimStatus[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "decided",
];

export function StatusBadge({ status }: Readonly<{ status: ClaimStatus }>) {
  return (
    <span className={`status status--${status}`}>
      <span className="status-dot" aria-hidden="true" />
      {statusLabel[status]}
    </span>
  );
}

export function Queue({ claims, onSelect }: Readonly<QueueProps>) {
  const [filter, setFilter] = useState<ClaimStatus | "all">("all");
  const visible = claims.filter(
    (claim) => filter === "all" || claim.status === filter,
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Claims operations</p>
          <h1>Claims queue</h1>
          <p className="muted">
            Review claims and follow the agent&apos;s work.
          </p>
        </div>
        <span className="queue-total">{claims.length} claims</span>
      </div>
      <section className="metrics" aria-label="Queue overview">
        {statuses.map((status) => (
          <div className="metric card" key={status}>
            <p>{statusLabel[status]}</p>
            <strong>
              {claims.filter((claim) => claim.status === status).length}
            </strong>
          </div>
        ))}
      </section>
      <section className="card queue-card" aria-labelledby="queue-title">
        <div className="section-heading">
          <div>
            <h2 id="queue-title">All claims</h2>
            <p className="muted">Select a claim to view its details.</p>
          </div>
          <label className="filter-label">
            <span>Status</span>
            <select
              value={filter}
              onChange={(event) => {
                setFilter(event.target.value as ClaimStatus | "all");
              }}
            >
              <option value="all">All statuses</option>
              {statuses.map((status) => (
                <option key={status} value={status}>
                  {statusLabel[status]}
                </option>
              ))}
            </select>
          </label>
        </div>
        {visible.length === 0 ? (
          <p className="empty-state">No claims match this status.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <caption className="sr-only">
                Claims and their current status
              </caption>
              <thead>
                <tr>
                  <th scope="col">Claim</th>
                  <th scope="col">Summary</th>
                  <th scope="col">Status</th>
                  <th scope="col">
                    <span className="sr-only">Action</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {visible.map((claim) => (
                  <tr key={claim.claim_id}>
                    <th scope="row" className="mono">
                      {claim.claim_id}
                    </th>
                    <td>{readable(claim.summary)}</td>
                    <td>
                      <StatusBadge status={claim.status} />
                    </td>
                    <td>
                      <button
                        className="text-button"
                        type="button"
                        onClick={() => {
                          onSelect(claim.claim_id);
                        }}
                        aria-label={`View ${claim.claim_id}`}
                      >
                        View <span aria-hidden="true">→</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
