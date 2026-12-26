const EXPECTED_ROLE = "hybrid_preview_ro";
const EXPECTED_DATABASE = "neondb";
// Endpoint belongs specifically to preview/feature/hybrid-preview-foundation.
// Do not replace with a generic *.neon.tech check: that could admit Production.
const EXPECTED_HOST = "ep-little-dawn-ao4gpkez.c-2.ap-southeast-1.aws.neon.tech";

export function assertPreviewDatabaseTarget(connectionString: string | undefined): void {
  if (!connectionString) {
    throw new Error("Preview database guard: DATABASE_URL is missing.");
  }

  let parsed: URL;
  try {
    parsed = new URL(connectionString);
  } catch {
    throw new Error("Preview database guard: DATABASE_URL is not a valid URL.");
  }

  if (parsed.protocol !== "postgres:" && parsed.protocol !== "postgresql:") {
    throw new Error("Preview database guard: only PostgreSQL URLs are allowed.");
  }

  if (parsed.hostname.toLowerCase() !== EXPECTED_HOST) {
    throw new Error("Preview database guard: host does not match the approved Neon STAGING endpoint.");
  }

  if (decodeURIComponent(parsed.pathname.replace(/^\//, "")) !== EXPECTED_DATABASE) {
    throw new Error("Preview database guard: database must be neondb.");
  }

  if (decodeURIComponent(parsed.username) !== EXPECTED_ROLE) {
    throw new Error("Preview database guard: role must be hybrid_preview_ro.");
  }

  if (!parsed.password) {
    throw new Error("Preview database guard: password is missing.");
  }
}
