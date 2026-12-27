import { neon } from "@neondatabase/serverless";
import { assertPreviewDatabaseTarget } from "./db-target";

const isPreview = process.env.VERCEL_ENV === "preview";
const connectionString = isPreview
  ? process.env.STAGING_OHLCV_READONLY_DATABASE_URL
  : process.env.DATABASE_URL;

if (!connectionString) {
  throw new Error(
    isPreview
      ? "STAGING_OHLCV_READONLY_DATABASE_URL is required for Preview."
      : "DATABASE_URL is required.",
  );
}

// Preview must use the dedicated, least-privilege Neon STAGING role.
// The Neon integration-owned DATABASE_URL is intentionally not used in Preview.
if (isPreview) {
  assertPreviewDatabaseTarget(connectionString);
}

const client = neon(connectionString);

// Keep the target guard at runtime as well as initialization so an unexpected
// environment change cannot silently redirect Preview queries.
export const sql = new Proxy(client, {
  apply(target, thisArg, args) {
    if (process.env.VERCEL_ENV === "preview") {
      assertPreviewDatabaseTarget(process.env.STAGING_OHLCV_READONLY_DATABASE_URL);
    }

    return Reflect.apply(target, thisArg, args);
  },
});
