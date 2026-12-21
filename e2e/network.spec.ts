import { createServer, type Server } from "node:http";
import { Socket } from "node:net";
import { expect, test } from "@playwright/test";

function serverPort(server: Server): number {
  const address = server.address();
  if (!address || typeof address === "string")
    throw new Error("Missing test address");
  return address.port;
}

test("blocks non-test traffic from the runner and browser", async ({
  page,
  request,
}) => {
  let hits = 0;
  const server = createServer((_request, response) => {
    hits += 1;
    response.end("unexpected");
  });
  await new Promise<void>((resolve) => {
    server.listen(0, "127.0.0.1", resolve);
  });
  const port = serverPort(server);
  const url = `http://127.0.0.1:${String(port)}/`;
  try {
    expect(() => new Socket().connect(port, "127.0.0.1")).toThrow(
      "Non-test network access is disabled",
    );
    await expect(fetch(url)).rejects.toThrow();
    await expect(request.get(url)).rejects.toThrow();
    expect((await page.goto("/"))?.status()).toBe(200);
    await expect(
      page.getByRole("heading", { name: "Claims queue" }),
    ).toBeVisible();
    const result = await page.evaluate(async (target) => {
      try {
        const response = await fetch(target);
        return response.status;
      } catch {
        return 0;
      }
    }, url);
    expect([0, 403]).toContain(result);
    expect(hits).toBe(0);
    expect((await request.get("/api/health")).ok()).toBe(true);
  } finally {
    await new Promise<void>((resolve, reject) => {
      server.close((error) => {
        if (error) reject(error);
        else resolve();
      });
    });
  }
});
