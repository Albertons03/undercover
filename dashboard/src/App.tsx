import { useEffect, useState } from "react";
import {
  getJson,
  postJson,
  type ClaimDetail,
  type ClaimSummary,
  type ExecutionEvent,
  type Handler,
} from "./api";
import { ClaimView } from "./ClaimView";
import { Queue } from "./Queue";

interface ReferenceData {
  handlers: Handler[];
  instructions: string;
  wording: string;
}

interface ActionError {
  claimId: string;
  message: string;
}

function useDashboard() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [claims, setClaims] = useState<ClaimSummary[] | null>(null);
  const [detail, setDetail] = useState<ClaimDetail | null>(null);
  const [events, setEvents] = useState<ExecutionEvent[]>([]);
  const [reference, setReference] = useState<ReferenceData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [referenceError, setReferenceError] = useState(false);
  const [actionError, setActionError] = useState<ActionError | null>(null);
  const [busyClaim, setBusyClaim] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [referenceRevision, setReferenceRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    let timer: number | undefined;
    let retries = 0;

    async function refresh() {
      try {
        const selected = selectedId
          ? Promise.all([
              getJson<ClaimDetail>(
                `/api/claims/${encodeURIComponent(selectedId)}`,
                controller.signal,
              ),
              getJson<ExecutionEvent[]>(
                `/api/claims/${encodeURIComponent(selectedId)}/execution`,
                controller.signal,
              ),
            ])
          : Promise.resolve(null);
        const [queue, selectedData] = await Promise.all([
          getJson<ClaimSummary[]>("/api/claims", controller.signal),
          selected,
        ]);
        if (!active) return;
        retries = 0;
        setClaims(queue);
        setLoadError(null);
        if (selectedData) {
          setDetail(selectedData[0]);
          setEvents(selectedData[1]);
        }
        if (
          queue.some((claim) => claim.status === "in_progress") ||
          selectedData?.[0].claim.status === "in_progress"
        ) {
          timer = window.setTimeout(() => {
            void refresh();
          }, 2000);
        }
      } catch {
        if (active) {
          setLoadError("Unable to load claims. Please try again.");
          if (retries < 3) {
            retries += 1;
            timer = window.setTimeout(
              () => {
                void refresh();
              },
              1000 * 2 ** (retries - 1),
            );
          }
        }
      }
    }

    void refresh();
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [selectedId, revision]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void Promise.all([
      getJson<Handler[]>("/api/handlers", controller.signal),
      getJson<string>("/api/agent/instructions", controller.signal),
      getJson<string>("/api/policy-wording", controller.signal),
    ])
      .then(([handlers, instructions, wording]) => {
        if (active) {
          setReference({ handlers, instructions, wording });
          setReferenceError(false);
        }
      })
      .catch(() => {
        if (active) setReferenceError(true);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [referenceRevision]);

  async function act(
    claimId: string,
    operation: "run" | "sign-off",
    body: object,
  ) {
    setBusyClaim(claimId);
    setActionError(null);
    try {
      await postJson(
        `/api/claims/${encodeURIComponent(claimId)}/${operation}`,
        body,
      );
      setRevision((value) => value + 1);
    } catch {
      setActionError({
        claimId,
        message:
          operation === "run"
            ? "Unable to start the agent. Refresh the claim and try again."
            : "Unable to sign off this payment. Refresh the claim and try again.",
      });
      setRevision((value) => value + 1);
    } finally {
      setBusyClaim(null);
    }
  }

  function showQueue() {
    setSelectedId(null);
    setDetail(null);
    setEvents([]);
    setActionError(null);
  }

  function selectClaim(claimId: string) {
    setSelectedId(claimId);
    setDetail(null);
    setEvents([]);
    setActionError(null);
  }

  return {
    selectedId,
    claims,
    detail,
    events,
    reference,
    loadError,
    referenceError,
    actionError,
    busyClaim,
    setRevision,
    setReferenceRevision,
    act,
    showQueue,
    selectClaim,
  };
}

function ClaimsContent({
  state,
}: Readonly<{ state: ReturnType<typeof useDashboard> }>) {
  const {
    selectedId,
    claims,
    detail,
    events,
    reference,
    loadError,
    actionError,
    busyClaim,
    setRevision,
    act,
    showQueue,
    selectClaim,
  } = state;
  let content = !loadError && <p role="status">Loading claims…</p>;
  if (selectedId) {
    content = !loadError && <p role="status">Loading claim…</p>;
    if (detail?.claim.claim_id === selectedId) {
      content = (
        <ClaimView
          key={selectedId}
          detail={detail}
          events={events}
          handlers={reference?.handlers ?? []}
          wording={reference?.wording ?? null}
          busy={busyClaim === selectedId}
          error={
            actionError?.claimId === selectedId ? actionError.message : null
          }
          onBack={showQueue}
          onRun={() => {
            void act(selectedId, "run", {});
          }}
          onSignOff={(handlerId) => {
            void act(selectedId, "sign-off", { handler_id: handlerId });
          }}
        />
      );
    }
  } else if (claims) {
    content = <Queue claims={claims} onSelect={selectClaim} />;
  }
  return (
    <>
      {loadError && (
        <div className="alert" role="alert">
          {loadError}{" "}
          <button
            type="button"
            className="text-button"
            onClick={() => {
              setRevision((value) => value + 1);
            }}
          >
            Retry
          </button>
        </div>
      )}
      {content}
    </>
  );
}

export function App() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [page, setPage] = useState<"claims" | "instructions">("claims");
  const state = useDashboard();
  const { reference, referenceError, setReferenceRevision } = state;

  return (
    <div className="app" data-theme={theme}>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            U
          </span>
          <div>
            <strong>UnderCover</strong>
            <small>Travel insurance</small>
          </div>
        </div>
        <p className="nav-heading">WORKSPACE</p>
        <nav aria-label="Main navigation">
          <button
            type="button"
            className={page === "claims" ? "nav-item active" : "nav-item"}
            aria-current={page === "claims" ? "page" : undefined}
            onClick={() => {
              setPage("claims");
              state.showQueue();
            }}
          >
            <span aria-hidden="true">▦</span> Claims queue
          </button>
          <button
            type="button"
            className={page === "instructions" ? "nav-item active" : "nav-item"}
            aria-current={page === "instructions" ? "page" : undefined}
            onClick={() => {
              setPage("instructions");
            }}
          >
            <span aria-hidden="true">≡</span> Agent instructions
          </button>
        </nav>
        <div className="sidebar-note">
          <span className="live-dot" />
          Pilot workspace
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <span>Claims workspace</span>
          <button
            className="theme-button"
            type="button"
            onClick={() => {
              setTheme(theme === "dark" ? "light" : "dark");
            }}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          >
            <span aria-hidden="true">{theme === "dark" ? "☀" : "☾"}</span>{" "}
            {theme === "dark" ? "Light mode" : "Dark mode"}
          </button>
        </header>
        <main className="main-content" id="main-content">
          {referenceError && (
            <div className="alert" role="alert">
              Unable to load policy wording, handlers or agent instructions.{" "}
              <button
                type="button"
                className="text-button"
                onClick={() => {
                  setReferenceRevision((value) => value + 1);
                }}
              >
                Retry
              </button>
            </div>
          )}
          {page === "instructions" ? (
            <section className="card panel instructions">
              <p className="eyebrow">Agent configuration</p>
              <h1>Agent instructions</h1>
              <p className="muted">
                Read-only instructions used by the UnderCover Agent.
              </p>
              {reference ? (
                <pre>{reference.instructions}</pre>
              ) : (
                <p>Loading instructions…</p>
              )}
            </section>
          ) : (
            <ClaimsContent state={state} />
          )}
        </main>
      </div>
    </div>
  );
}
