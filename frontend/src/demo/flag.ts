/**
 * Whether this build is the public demo.
 *
 * A build-time constant, not a runtime setting. Vite substitutes the literal,
 * so the demo adapter and DuckDB are tree-shaken out of the real application's
 * bundle and the real client is tree-shaken out of the demo's — the two cannot
 * be switched between by anything the deployed site can reach.
 */
export const DEMO = import.meta.env.VITE_DEMO === "1";
