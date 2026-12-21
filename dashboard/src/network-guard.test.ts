import dns from "node:dns";
import { Socket } from "node:net";
import { expect, it } from "vitest";

it("blocks non-test TCP and DNS requests", () => {
  expect(() => new Socket().connect(5190, "127.0.0.1")).toThrow(
    "Non-test network access is disabled",
  );
  expect(() => {
    dns.resolve4("example.invalid", () => {
      throw new Error("Unexpected DNS callback");
    });
  }).toThrow("Non-test network access is disabled");
});
