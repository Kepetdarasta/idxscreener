const EXPECTED_ROLE = "hybrid_preview_ro";
const EXPECTED_DATABASE = "neondb";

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

  const hostname = parsed.hostname.toLowerCase();
  if (!hostname.endsWith(".neon.tech")) {
    throw new Error("Preview database guard: host must be a Neon endpoint.");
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
