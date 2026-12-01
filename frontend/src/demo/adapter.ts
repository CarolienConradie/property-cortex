import { HttpStatusError } from "@/lib/httpError";
import { query } from "./duckdb";

/**
 * The demo's stand-in for the API.
 *
 * Every read is answered from a file in `public/demo/`, built by
 * `scripts/build_demo_export.py`. Every write is refused here, with the same
 * `HttpStatusError` shape the real client throws, so the pages handle it the
 * way they already handle a server saying no.
 *
 * The refusal is not the security boundary — a static deployment has no backend
 * to reach and no origin to point at one, which is the actual guarantee. This
 * exists so that a mutating call fails loudly and testably rather than hanging
 * on a request to a path that does not exist.
 */

/** Caps copied from `app/api/v1/map.py`, so the demo bounds a response as the API does. */
const MAX_MAP_FEATURES = 5000;
const MAX_MAP_FEATURES_DETAILED = 20000;
const MAX_AMENITY_FEATURES = 2000;

const jsonCache = new Map<string, Promise<unknown>>();

function loadJson<T>(name: string): Promise<T> {
  const url = `${import.meta.env.BASE_URL}demo/${name}.json`;
  let pending = jsonCache.get(url) as Promise<T> | undefined;
  if (!pending) {
    pending = fetch(url).then((response) => {
      if (!response.ok) {
        throw new HttpStatusError(`demo data missing: ${name}.json`, response.status);
      }
      return response.json() as Promise<T>;
    });
    jsonCache.set(url, pending as Promise<unknown>);
  }
  return pending;
}

/** A single-quoted SQL literal. Read-only engine, but a quote still breaks the query. */
function lit(value: string): string {
  return `'${value.replace(/'/g, "''")}'`;
}

/** A finite number, or null — so a malformed query parameter drops its filter. */
function num(value: string | null): number | null {
  if (value === null || value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function bbox(params: URLSearchParams): string {
  const sw_lat = num(params.get("sw_lat")) ?? -90;
  const ne_lat = num(params.get("ne_lat")) ?? 90;
  const sw_lng = num(params.get("sw_lng")) ?? -180;
  const ne_lng = num(params.get("ne_lng")) ?? 180;
  return `latitude BETWEEN ${sw_lat} AND ${ne_lat} AND longitude BETWEEN ${sw_lng} AND ${ne_lng}`;
}

interface SaleRow {
  property_id: string;
  latitude: number;
  longitude: number;
  property_type: string;
  postcode: string | null;
  h3_9: string | null;
  h3_10: string | null;
  location_accuracy: string | null;
  district: string;
  price: number;
  sale_date: string;
  build_form: string | null;
  tenure: string | null;
  new_build: boolean | null;
}

/** The latest sale per property, which is what the API's LATERAL join selects. */
function latestSales(where: string): string {
  return `
    SELECT * FROM (
      SELECT *, row_number() OVER (PARTITION BY property_id ORDER BY sale_date DESC) AS rn
      FROM sales
      WHERE ${where}
    ) WHERE rn = 1
  `;
}

async function mapProperties(params: URLSearchParams) {
  const zoom = num(params.get("zoom")) ?? 12;
  const propertyType = params.get("property_type");
  const minPrice = num(params.get("min_price"));
  const maxPrice = num(params.get("max_price"));

  const filters = [
    propertyType ? `property_type = ${lit(propertyType)}` : null,
    minPrice !== null ? `price >= ${minPrice}` : null,
    maxPrice !== null ? `price <= ${maxPrice}` : null,
  ].filter(Boolean);

  const limit = zoom < 14 ? MAX_MAP_FEATURES : MAX_MAP_FEATURES_DETAILED;
  const rows = await query<SaleRow>(`
    SELECT property_id, latitude, longitude, property_type, h3_10, location_accuracy,
           district, price
    FROM (${latestSales(bbox(params))})
    ${filters.length ? `WHERE ${filters.join(" AND ")}` : ""}
    LIMIT ${limit}
  `);

  return {
    type: "FeatureCollection",
    features: rows.map((row) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [row.longitude, row.latitude] },
      properties: {
        id: row.property_id,
        type: row.property_type,
        // The extract carries no room counts or floor areas: Price Paid does
        // not record them. Null, not a guess.
        bedrooms: null,
        bathrooms: null,
        erf_size: null,
        floor_area: null,
        h3: row.h3_10,
        location_accuracy: row.location_accuracy,
        market_value: row.price,
        municipality: row.district,
      },
    })),
  };
}

async function mapAmenities(params: URLSearchParams) {
  const amenityType = params.get("amenity_type");
  const category = params.get("category");
  const filters = [
    bbox(params),
    amenityType ? `amenity_type = ${lit(amenityType)}` : null,
    category ? `category = ${lit(category)}` : null,
  ].filter(Boolean);

  const rows = await query<{
    osm_id: number;
    amenity_type: string;
    name: string | null;
    category: string | null;
    latitude: number;
    longitude: number;
  }>(`
    SELECT osm_id, amenity_type, name, category, latitude, longitude
    FROM amenities WHERE ${filters.join(" AND ")} LIMIT ${MAX_AMENITY_FEATURES}
  `);

  return {
    type: "FeatureCollection",
    features: rows.map((row) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [row.longitude, row.latitude] },
      properties: {
        id: String(row.osm_id),
        type: row.amenity_type,
        name: row.name,
        category: row.category,
      },
    })),
  };
}

/** The Property shape `/properties/{id}` and the search results return. */
function asProperty(row: SaleRow) {
  return {
    id: row.property_id,
    property_type: row.property_type,
    postcode: row.postcode,
    latitude: row.latitude,
    longitude: row.longitude,
    h3_8: null,
    h3_9: row.h3_9,
    h3_10: row.h3_10,
    country_code: "GB",
    location_accuracy: row.location_accuracy,
    // Price Paid records none of these. The live API returns the column, so the
    // demo returns the column — empty, rather than filled in with a plausible
    // number that no source supports.
    bedrooms: null,
    bathrooms: null,
    erf_size_sq_m: null,
    floor_area_sq_m: null,
    parking: null,
    garage: null,
    year_built: null,
    has_pool: false,
    has_security: false,
    has_fibre: false,
    has_solar: false,
    has_inverter: false,
    suburb_code: null,
    market_value: row.price,
    municipality: row.district,
    build_form: row.build_form,
    tenure: row.tenure,
    new_build: row.new_build,
  };
}

async function propertySearch(params: URLSearchParams) {
  const q = (params.get("q") ?? "").trim();
  const propertyType = params.get("property_type");
  const page = Math.max(1, Math.trunc(num(params.get("page")) ?? 1));
  const pageSize = Math.min(100, Math.max(1, Math.trunc(num(params.get("page_size")) ?? 20)));

  const filters = [
    q ? `(postcode ILIKE ${lit(`%${q}%`)} OR district ILIKE ${lit(`%${q}%`)})` : null,
    propertyType ? `property_type = ${lit(propertyType)}` : null,
  ].filter(Boolean);
  const where = filters.length ? filters.join(" AND ") : "TRUE";

  const [{ total }] = await query<{ total: number }>(
    `SELECT count(*) AS total FROM (${latestSales(where)})`,
  );
  const rows = await query<SaleRow>(`
    SELECT * FROM (${latestSales(where)})
    ORDER BY price DESC, property_id
    LIMIT ${pageSize} OFFSET ${(page - 1) * pageSize}
  `);
  return { total, page, page_size: pageSize, results: rows.map(asProperty) };
}

async function property(propertyId: string) {
  const rows = await query<SaleRow>(
    `SELECT * FROM (${latestSales(`property_id = ${lit(propertyId)}`)})`,
  );
  if (!rows.length) throw new HttpStatusError("Property not found", 404);
  return asProperty(rows[0]);
}

async function valuationHistory(propertyId: string) {
  const rows = await query<{ sale_date: string; price: number; district: string }>(`
    SELECT sale_date, price, district FROM sales
    WHERE property_id = ${lit(propertyId)} ORDER BY sale_date DESC
  `);
  if (!rows.length) throw new HttpStatusError("Property not found", 404);
  return {
    property_id: propertyId,
    valuations: rows.map((row) => ({
      valuation_date: row.sale_date,
      market_value: row.price,
      source: "land_registry_demo",
      category: row.district,
    })),
  };
}

export interface DemoManifest {
  generated_at: string;
  git_commit: string | null;
  counts: Record<string, number>;
  districts: string[];
  sources: { name: string; licence: string; attribution?: string; rows?: number }[];
  model: { trained_on_rows: number | null; trained_at: string | null };
  caveats: string[];
}

export const loadManifest = () => loadJson<DemoManifest>("manifest");

export interface WorkedValuation {
  property_id: string;
  predicted_value: number;
  interval: { lower: number; upper: number; nominal_coverage: number };
  demo: {
    district: string;
    sale_date: string;
    recorded_price: number;
    district_in_training_set: boolean;
  };
}

/** The precomputed worked valuations, for the dashboard's summary panel. */
export async function loadValuations(): Promise<WorkedValuation[]> {
  const file = await loadJson<{ valuations: WorkedValuation[] }>("valuations");
  return file.valuations;
}

interface ValuationsFile {
  valuations: (Record<string, unknown> & { property_id: string })[];
  feature_sources: Record<string, string>;
  failures: { property_id: string; reason: string }[];
}

async function valuationExplanation(propertyId: string) {
  const file = await loadJson<ValuationsFile>("valuations");
  const found = file.valuations.find((v) => v.property_id === propertyId);
  if (!found) {
    // 404 and not a 500: the demo precomputes a dozen valuations, and a
    // property outside that dozen genuinely has no explanation to serve. The
    // page already renders a 404 here as "no valuation available" rather than
    // as an error, because a live model answers the same way for a property it
    // cannot price.
    throw new HttpStatusError(
      "No precomputed valuation for this property in the demo. The demo ships a " +
        "dozen worked valuations; the live model values any property it has features for.",
      404,
    );
  }
  return { ...found, feature_sources: file.feature_sources };
}

/** Paths the demo answers, in match order. */
const ROUTES: [RegExp, (match: RegExpMatchArray, params: URLSearchParams) => Promise<unknown>][] = [
  [/^\/ml\/evaluation$/, async (_m, params) => {
    const country = (params.get("country") ?? "GB").toUpperCase();
    if (country !== "GB") {
      throw new HttpStatusError(`No evaluation report for ${country}.`, 404);
    }
    return loadJson("evaluation");
  }],
  [/^\/ml\/valuation\/([^/]+)$/, async (m) => valuationExplanation(m[1])],
  [/^\/properties\/coverage$/, async (_m, params) => {
    const country = (params.get("country") ?? "GB").toUpperCase();
    if (country !== "GB") return { municipalities: [], property_types: [], total_properties: 0 };
    return loadJson("coverage");
  }],
  [/^\/properties\/search$/, async (_m, params) => propertySearch(params)],
  [/^\/properties\/([^/]+)\/valuation$/, async (m) => valuationHistory(m[1])],
  [/^\/properties\/([^/]+)$/, async (m) => property(m[1])],
  [/^\/map\/coverage$/, async (_m, params) => {
    const country = (params.get("country") ?? "GB").toUpperCase();
    if (country !== "GB") return { type: "FeatureCollection", features: [] };
    // A separate endpoint from /properties/coverage, and a separate file: one
    // is the table of districts, the other the shapes drawn on the evaluation
    // page. Serving only the first left that page captioned "0 districts".
    return loadJson("map_coverage");
  }],
  [/^\/map\/properties$/, async (_m, params) => mapProperties(params)],
  [/^\/map\/amenities$/, async (_m, params) => mapAmenities(params)],
];

/**
 * Answer one API call from the demo bundle, or refuse it.
 *
 * `path` arrives either bare (`/ml/evaluation`, from `apiFetch`) or already
 * prefixed (`/api/v1/map/properties`, from `lib/map.ts`), so the prefix is
 * stripped before matching rather than matched twice.
 */
export async function demoFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const method = (options?.method ?? "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    throw new HttpStatusError(
      `This is a read-only demo: ${method} ${path} is not available. There is no ` +
        "backend here to write to.",
      405,
    );
  }

  // A fixed, unroutable base. Only the pathname and the query are read, and
  // depending on window.location here would tie this module to a DOM for no
  // reason — nothing is ever fetched from this origin.
  const url = new URL(path, "http://demo.invalid");
  const route = url.pathname.replace(/^\/api\/v1/, "");

  // Refused ahead of the route table, and for every method including GET.
  // There are no accounts in the demo, so there is no such thing as the current
  // user, an API key, or a session to read.
  if (route.startsWith("/auth/")) {
    throw new HttpStatusError(
      "Accounts are not part of this demo. The real application is invite-only.",
      403,
    );
  }

  for (const [pattern, handler] of ROUTES) {
    const match = route.match(pattern);
    if (match) return (await handler(match, url.searchParams)) as T;
  }
  throw new HttpStatusError(`Not available in this demo: ${route}`, 404);
}
