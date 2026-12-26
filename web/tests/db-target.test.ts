import assert from "node:assert/strict";
import test from "node:test";
import { assertPreviewDatabaseTarget } from "../lib/db-target.ts";

const host = "ep-little-dawn-ao4gpkez.c-2.ap-southeast-1.aws.neon.tech";
const safeUrl = `postgresql://hybrid_preview_ro:secret@${host}/neondb?sslmode=require`;

test("accepts the exact Neon STAGING endpoint and read-only role", () => {
  assert.doesNotThrow(() => assertPreviewDatabaseTarget(safeUrl));
});

test("rejects a missing connection string", () => {
  assert.throws(() => assertPreviewDatabaseTarget(undefined), /DATABASE_URL is missing/);
});

test("rejects other Neon endpoints, including Production", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget("postgresql://hybrid_preview_ro:secret@ep-wandering-glitter-aowqy2fm.c-2.ap-southeast-1.aws.neon.tech/neondb"),
    /host does not match the approved Neon STAGING endpoint/
  );
});

test("rejects non-Neon hosts", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget("postgresql://hybrid_preview_ro:secret@db.example.com/neondb"),
    /host does not match the approved Neon STAGING endpoint/
  );
});

test("rejects a non-read-only database role", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget(`postgresql://postgres:secret@${host}/neondb`),
    /role must be hybrid_preview_ro/
  );
});

test("rejects a database other than neondb", () => {
  assert.throws(
    () => assertPreviewDatabaseTarget(`postgresql://hybrid_preview_ro:secret@${host}/production`),
    /database must be neondb/
  );
});

test("rejects non-PostgreSQL URLs", () => {
  assert.throws(() => assertPreviewDatabaseTarget("https://example.com"), /only PostgreSQL URLs are allowed/);
});
