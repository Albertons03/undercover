import { expect, test } from "@playwright/test";

test("queue, themes, instructions and referred claim", async ({ page }) => {
  test.setTimeout(120000);
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.getByText("25 claims")).toBeVisible();
  await expect
    .poll(async () =>
      page.evaluate(async () => {
        await Promise.all([
          document.fonts.load('400 16px "Inter"'),
          document.fonts.load('400 16px "JetBrains Mono"'),
        ]);
        return (
          document.fonts.check('400 16px "Inter"') &&
          document.fonts.check('400 16px "JetBrains Mono"')
        );
      }),
    )
    .toBe(true);
  await page.getByRole("button", { name: "Switch to light mode" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".app")).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(page.locator(".app")).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "View CLM-1001" }).click();
  await page.getByRole("button", { name: "Run agent" }).click();
  await expect(page.getByText("Decision: refer")).toBeVisible({
    timeout: 100000,
  });
  await expect(page.getByRole("button", { name: "Run agent" })).toHaveCount(0);
  await page.getByRole("button", { name: "Agent instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});

test("over-limit approval requires handler sign-off", async ({
  page,
  request,
}) => {
  const claimResponse = await request.get("/api/claims/CLM-1002");
  expect(claimResponse.ok()).toBeTruthy();
  const detail = (await claimResponse.json()) as {
    claim: { items: { description: string; amount_cents: number }[] };
  };
  const start = await request.post("/api/claims/CLM-1002/start");
  expect(start.ok()).toBeTruthy();
  const { run_id: runId } = (await start.json()) as { run_id: string };
  const amount = 100001;
  let remaining = amount;
  const items = detail.claim.items.map((item) => {
    const eligible = Math.min(item.amount_cents, remaining);
    remaining -= eligible;
    return {
      description: item.description,
      claimed_cents: item.amount_cents,
      eligible_cents: eligible,
    };
  });
  expect(remaining).toBe(0);
  const response = await request.post("/api/claims/CLM-1002/decision", {
    data: {
      run_id: runId,
      decision: {
        outcome: "approve",
        payout_cents: amount,
        calculation: {
          items,
          offset_cents: 0,
          deductible_cents: 0,
          benefit_cap_cents: amount,
          payout_cents: amount,
        },
        reason: "The policy applies.",
        explanation: "The policy applies. The decision follows the wording.",
        policy_sections: ["10"],
      },
    },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto("/");
  await page.getByRole("button", { name: "View CLM-1002" }).click();
  await expect(page.getByText(/does not authenticate/)).toBeVisible();
  await page.getByLabel("Handler").selectOption("HND-01");
  await page
    .getByRole("button", { name: "Sign off simulated payment" })
    .click();
  await expect(
    page.getByText("Simulated payment recorded: $1,000.01."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign off simulated payment" }),
  ).toHaveCount(0);
});

test("mobile layout keeps controls available in both themes", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.getByLabel("Status")).toBeVisible();
  await page.getByRole("button", { name: "Switch to light mode" }).click();
  await expect(
    page.getByRole("button", { name: "Switch to dark mode" }),
  ).toBeInViewport();
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(
    page.getByRole("button", { name: "Switch to light mode" }),
  ).toBeInViewport();
});
