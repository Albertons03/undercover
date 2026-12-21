import { unlink } from "node:fs/promises";

export default async function teardown() {
  const database = process.env.UNDERCOVER_E2E_DB;
  if (!database) {
    throw new Error("Missing browser test database path");
  }
  await unlink(database);
}
