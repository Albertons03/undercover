import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import type { ClaimDetail, ClaimStatus, ExecutionEvent } from "./api";

const detail: ClaimDetail = {
  claim: {
    claim_id: "CLM-1",
    status: "waiting",
    summary: "Lost bag",
    claim_type: "baggage",
    policy_id: "POL-1",
    customer_id: "CUS-1",
    submitted_on: "2025-01-01",
    incident_date: "2025-01-01",
    incident_location: "Paris",
    story: "A bag was lost.",
    amount_claimed_cents: 150000,
    items: [{ description: "Bag", category: "baggage", amount_cents: 150000 }],
    documents: [
      { name: "Receipt", type: "receipt", content: "Receipt content" },
    ],
  },
  policy: {
    policy_id: "POL-1",
    plan: "standard",
    add_ons: ["baggage"],
    purchased_on: "2024-12-01",
    travelers: ["Traveler"],
    trip: {
      destination: "Paris",
      departs_on: "2025-01-01",
      returns_on: "2025-01-10",
      trip_cost_cents: 300000,
    },
  },
  customer: {
    customer_id: "CUS-1",
    previous_claims: [
      {
        claim_id: "OLD-1",
        filed_on: "2024-01-01",
        summary: "Previous claim",
        outcome: "approved",
        amount_paid_cents: 10000,
      },
    ],
  },
  decision: null,
  sign_off_handler_id: null,
  payment: null,
};

function setup(status: ClaimStatus = "waiting", events: ExecutionEvent[] = []) {
  const claim = structuredClone(detail);
  claim.claim.status = status;
  const fetchMock = vi.fn(
    async (input: string | URL | Request, init?: RequestInit) => {
      await Promise.resolve();
      const path = input instanceof Request ? input.url : input.toString();
      if (init?.method === "POST") return Response.json({});
      if (path === "/api/claims") return Response.json([claim.claim]);
      if (path.endsWith("/execution")) return Response.json(events);
      if (path === "/api/claims/CLM-1") return Response.json(claim);
      if (path === "/api/handlers")
        return Response.json([
          { handler_id: "HND-1", name: "Alex", can_approve_over_limit: true },
        ]);
      if (path === "/api/agent/instructions")
        return Response.json("Use the policy.");
      if (path === "/api/policy-wording")
        return Response.json("Policy wording.");
      throw new Error(`Unexpected request: ${path}`);
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  return { claim, fetchMock };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("loads and filters the queue, navigates to detail and displays instructions", async () => {
  setup();
  expect(screen.getByRole("status").textContent).toContain("Loading claims");
  await screen.findByRole("button", { name: "View CLM-1" });
  fireEvent.change(screen.getByLabelText("Status"), {
    target: { value: "decided" },
  });
  expect(screen.getByText("No claims match this status.")).toBeDefined();
  fireEvent.change(screen.getByLabelText("Status"), {
    target: { value: "all" },
  });
  fireEvent.click(screen.getByRole("button", { name: "View CLM-1" }));
  expect(await screen.findByText("A bag was lost.")).toBeDefined();
  expect(screen.getByText("Receipt content")).toBeDefined();
  expect(screen.getByText("Previous claim")).toBeDefined();
  expect(screen.getByText("Policy wording.")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Back to queue" }));
  expect(screen.getByRole("button", { name: "View CLM-1" })).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Agent instructions" }));
  expect(screen.getByText("Use the policy.")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("switches themes and starts an agent run", async () => {
  const { fetchMock } = setup();
  fireEvent.click(screen.getByRole("button", { name: "Switch to light mode" }));
  expect(document.querySelector(".app")?.getAttribute("data-theme")).toBe(
    "light",
  );
  fireEvent.click(screen.getByRole("button", { name: "Switch to dark mode" }));
  expect(document.querySelector(".app")?.getAttribute("data-theme")).toBe(
    "dark",
  );
  fireEvent.click(await screen.findByRole("button", { name: "View CLM-1" }));
  fireEvent.click(await screen.findByRole("button", { name: "Run agent" }));
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1/run",
      expect.objectContaining({ method: "POST" }),
    );
  });
});

it("requires a handler for simulated sign-off", async () => {
  const { claim, fetchMock } = setup("waiting_for_sign_off");
  claim.decision = {
    outcome: "approve",
    payout_cents: 150000,
    reason: "Covered.",
    explanation: "Covered. The policy applies.",
    policy_sections: ["1"],
    calculation: {
      items: [
        { description: "Bag", claimed_cents: 150000, eligible_cents: 150000 },
      ],
      offset_cents: 0,
      deductible_cents: 0,
      benefit_cap_cents: 150000,
      payout_cents: 150000,
    },
  };
  fireEvent.click(await screen.findByRole("button", { name: "View CLM-1" }));
  expect(await screen.findByText(/does not authenticate/)).toBeDefined();
  expect(
    screen.getByText("$1,500.00", { selector: ".decision-heading strong" }),
  ).toBeDefined();
  const button = screen.getByRole<HTMLButtonElement>("button", {
    name: "Sign off simulated payment",
  });
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Handler"), {
    target: { value: "HND-1" },
  });
  fireEvent.click(button);
  await waitFor(() => {
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/claims/CLM-1/sign-off",
      expect.objectContaining({ body: '{"handler_id":"HND-1"}' }),
    );
  });
});

it("shows a safe failure and allows retry", async () => {
  const { fetchMock } = setup("waiting", [
    {
      event_id: 1,
      timestamp: "2025-01-01T00:00:00Z",
      kind: "error",
      operation: "run",
      status: "timeout",
    },
  ]);
  fireEvent.click(await screen.findByRole("button", { name: "View CLM-1" }));
  expect(await screen.findByText("The agent run timed out.")).toBeDefined();
  fetchMock.mockRejectedValueOnce(new Error("offline"));
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText(/Unable to start the agent/)).toBeDefined();
});

it("reports loading failures and retries", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  render(<App />);
  expect(await screen.findByText(/Unable to load claims/)).toBeDefined();
  expect(
    await screen.findByText(/Unable to load policy wording/),
  ).toBeDefined();
  expect(screen.getAllByRole("button", { name: "Retry" })).toHaveLength(2);
});

it("recovers polling after a transient failure and stops after completion", async () => {
  vi.useFakeTimers();
  const { claim, fetchMock } = setup("in_progress");
  await act(async () => {
    await Promise.resolve();
  });
  expect(screen.getByRole("button", { name: "View CLM-1" })).toBeDefined();
  fetchMock.mockRejectedValueOnce(new Error("offline"));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(2000);
  });
  expect(screen.getByText(/Unable to load claims/)).toBeDefined();
  claim.claim.status = "decided";
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1000);
  });
  expect(screen.queryByText(/Unable to load claims/)).toBeNull();
  const calls = fetchMock.mock.calls.length;
  await act(async () => {
    await vi.advanceTimersByTimeAsync(10000);
  });
  expect(fetchMock).toHaveBeenCalledTimes(calls);
});

it("stops automatic retries after repeated polling failures", async () => {
  vi.useFakeTimers();
  const { fetchMock } = setup("in_progress");
  await act(async () => {
    await Promise.resolve();
  });
  expect(screen.getByRole("button", { name: "View CLM-1" })).toBeDefined();
  fetchMock.mockRejectedValue(new Error("offline"));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(2000 + 1000 + 2000 + 4000);
  });
  expect(screen.getByText(/Unable to load claims/)).toBeDefined();
  const calls = fetchMock.mock.calls.length;
  await act(async () => {
    await vi.advanceTimersByTimeAsync(20000);
  });
  expect(fetchMock).toHaveBeenCalledTimes(calls);
});
