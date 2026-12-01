/// <reference types="vite/client" />

interface ImportMetaEnv {
  /**
   * "1" in the public demo build, unset otherwise. See src/demo/flag.ts.
   *
   * Deliberately not a backend URL. The application addresses its API with the
   * relative path `/api/v1` (src/lib/utils.ts), so there is no variable that
   * could point a deployment at a database, and the demo cannot be made to
   * reach one by setting one.
   */
  readonly VITE_DEMO?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
