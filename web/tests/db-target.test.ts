import assert from "node:assert/strict";
import test from "node:test";
import { assertPreviewDatabaseTarget } from "../lib/db-target.ts";

const safeUrl = "postgresql://hybrid_preview_ro:secret@ep-example.ap-southeast-1.aws.neon.tech/neondb?sslmode=require";

test("accepts the dedicated Neon STAGING read-only role", () => {
  assert.doesNotThrow(() => assertPreviewDatabaseTarget(safeUrl));
});

test("rejects a missing connection string", () => {
  assert.throws(() => assertPreviewDatabaseTarget(undefined), /DATABASE_URL is missing/);
});

test("rejects non-Neon hosts", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget("postgresql://hybrid_preview_ro:secret@db.example.com/neondb"),
    /host must be a Neon endpoint/
  );
});

test("rejects a non-read-only database role", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget("postgresql://postgres:secret@ep-example.ap-southeast-1.aws.neon.tech/neondb"),
    /role must be hybrid_preview_ro/
  );
});

test("rejects a database other than neondb", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget("postgresql://hybrid_preview_ro:secret@ep-example.ap-southeast-1.aws.neon.tech/production"),
    /database must be neondb/
  );
});

test("rejects non-PostgreSQL URLs", () => {
  assert.throws(() => assertPreviewDatabaseTarget("https://example.com"), /only PostgreSQL URLs are allowed/);
});
