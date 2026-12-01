import type { AsyncDuckDB, AsyncDuckDBConnection } from "@duckdb/duckdb-wasm";

/**
 * DuckDB-WASM over the demo's Parquet files.
 *
 * Loaded lazily, and from jsDelivr rather than from this deployment. Both
 * choices are about size:
 *
 * - `duckdb-eh.wasm` is 33 MB raw and 5.9 MB brotli. Firebase Hosting on the
 *   Spark plan allows 360 MB of transfer a day, so serving the engine himself
 *   would spend a sixtieth of the daily allowance on every cold visit and take
 *   the demo from roughly 128 visits a day to fewer than 60. jsDelivr is
 *   DuckDB's own documented default, is free, and does not count against it.
 * - 5.9 MB is also the wrong thing to put in front of a reviewer before the
 *   page has said anything. The evaluation figures and the worked valuations
 *   are plain JSON and render immediately; this engine is fetched only when
 *   someone opens the map or the search, where filtering 24,180 sales and
 *   35,698 amenity points by bounding box is genuinely a query rather than an
 *   array scan.
 */

const TABLES = ["sales", "amenities"] as const;

let opening: Promise<AsyncDuckDBConnection> | null = null;

/** The shared connection, opened once per page load. */
export function connection(): Promise<AsyncDuckDBConnection> {
  // A second caller while the first is still instantiating must await the same
  // promise, or two workers race to register the same file names.
  opening ??= open().catch((error) => {
    // Cleared so a later visit to the map retries rather than replaying a
    // failure from a dropped connection on first load.
    opening = null;
    throw error;
  });
  return opening;
}

async function open(): Promise<AsyncDuckDBConnection> {
  const duckdb = await import("@duckdb/duckdb-wasm");
  const bundle = await duckdb.selectBundle(duckdb.getJsDelivrBundles());
  const workerUrl = URL.createObjectURL(
    new Blob([`importScripts("${bundle.mainWorker}");`], { type: "text/javascript" }),
  );
  const worker = new Worker(workerUrl);
  // VoidLogger, not ConsoleLogger: the default logs every query, and the map
  // issues one per pan.
  const db = new duckdb.AsyncDuckDB(new duckdb.VoidLogger(), worker);
  await db.instantiate(bundle.mainModule, bundle.pthreadWorker);
  URL.revokeObjectURL(workerUrl);
  const conn = await db.connect();
  await registerTables(db, conn);
  return conn;
}

/**
 * Register each Parquet file as a view.
 *
 * The whole file is fetched and handed over as a buffer rather than read over
 * HTTP by DuckDB's httpfs. Range requests are the fragile part of this stack —
 * DuckDB probes with a HEAD carrying a Range header and expects a 206, which
 * not every host answers, and its own docs record range reads failing on
 * Firefox. These files are a few hundred kilobytes, so fetching them whole is
 * both simpler and faster, and it works on any host that can serve a file.
 */
async function registerTables(db: AsyncDuckDB, conn: AsyncDuckDBConnection): Promise<void> {
  await Promise.all(
    TABLES.map(async (name) => {
      const url = `${import.meta.env.BASE_URL}demo/${name}.parquet`;
      const response = await fetch(url);
      if (!response.ok) {
        throw new Error(`demo data missing: ${url} returned ${response.status}`);
      }
      await db.registerFileBuffer(
        `${name}.parquet`,
        new Uint8Array(await response.arrayBuffer()),
      );
    }),
  );
  for (const name of TABLES) {
    await conn.query(
      `CREATE OR REPLACE VIEW ${name} AS SELECT * FROM read_parquet('${name}.parquet')`,
    );
  }
}

/** Run a query and return plain rows, with BigInt counts narrowed to numbers. */
export async function query<T>(sql: string): Promise<T[]> {
  const conn = await connection();
  const table = await conn.query(sql);
  return table.toArray().map((row) => {
    const plain: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(row.toJSON())) {
      // DuckDB returns counts as BigInt and dates as Arrow values. Neither
      // survives JSON.stringify, and react-query serialises query data.
      plain[key] = typeof value === "bigint" ? Number(value) : value;
    }
    return plain as T;
  });
}
