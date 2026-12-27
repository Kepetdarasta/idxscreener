import { neon } from "@neondatabase/serverless";
import { assertPreviewDatabaseTarget } from "./db-target";

const connectionString = process.env.DATABASE_URL;

if (!connectionString) {
  throw new Error("DATABASE_URL is required.");
}

const client = neon(connectionString);

// Keep the exact STAGING guard, but defer it until a query is executed.
// Next.js imports this module while collecting route configuration during build;
// validating a runtime database target at module evaluation breaks Preview builds.
export const sql = new Proxy(client, {
  apply(target, thisArg, args) {
    if (process.env.VERCEL_ENV === "preview") {
      assertPreviewDatabaseTarget(process.env.DATABASE_URL);
    }

    return Reflect.apply(target, thisArg, args);
  },
});
