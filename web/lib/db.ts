import { neon } from "@neondatabase/serverless";
import { assertPreviewDatabaseTarget } from "./db-target";

// Preview Vercel harus gagal tertutup jika DATABASE_URL bukan Neon STAGING
// dengan role read-only khusus. Environment lokal dan Production tidak diubah.
if (process.env.VERCEL_ENV === "preview") {
  assertPreviewDatabaseTarget(process.env.DATABASE_URL);
}

if (!process.env.DATABASE_URL) {
  throw new Error("DATABASE_URL is required.");
}

export const sql = neon(process.env.DATABASE_URL);
