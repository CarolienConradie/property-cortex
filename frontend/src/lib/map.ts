import type {
  GeoJSONFeatureCollection,
  SuburbBoundary,
  ViewportBounds,
  MapFilters,
} from "@/types/map";

const BASE_URL = window.location.origin;

async function mapFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`);
  if (!res.ok) throw new Error(`Map API error: ${res.statusText}`);
  return res.json();
}

function buildBboxQuery(bounds: ViewportBounds): string {
  return `sw_lat=${bounds.sw_lat}&sw_lng=${bounds.sw_lng}&ne_lat=${bounds.ne_lat}&ne_lng=${bounds.ne_lng}`;
}

export async function fetchProperties(
  bounds: ViewportBounds,
  zoom: number,
  filters?: MapFilters,
): Promise<GeoJSONFeatureCollection> {
  const params = [`zoom=${zoom}`, buildBboxQuery(bounds)];
  if (filters?.propertyType) params.push(`property_type=${filters.propertyType}`);
  if (filters?.minPrice != null) params.push(`min_price=${filters.minPrice}`);
  if (filters?.maxPrice != null) params.push(`max_price=${filters.maxPrice}`);
  return mapFetch<GeoJSONFeatureCollection>(`/api/v1/map/properties?${params.join("&")}`);
}

export async function fetchAmenities(
  bounds: ViewportBounds,
  filters?: MapFilters,
): Promise<GeoJSONFeatureCollection> {
  const params = [buildBboxQuery(bounds)];
  if (filters?.amenityType) params.push(`amenity_type=${filters.amenityType}`);
  if (filters?.amenityCategory) params.push(`category=${filters.amenityCategory}`);
  return mapFetch<GeoJSONFeatureCollection>(`/api/v1/map/amenities?${params.join("&")}`);
}

export async function fetchSuburbBoundaries(
  bounds: ViewportBounds,
): Promise<{ suburbs: SuburbBoundary[] }> {
  return mapFetch<{ suburbs: SuburbBoundary[] }>(
    `/api/v1/map/suburb-boundaries?${buildBboxQuery(bounds)}`,
  );
}

export async function fetchCrime(
  bounds: ViewportBounds,
  category?: string | null,
): Promise<GeoJSONFeatureCollection> {
  const params = [buildBboxQuery(bounds)];
  if (category) params.push(`category=${category}`);
  return mapFetch<GeoJSONFeatureCollection>(`/api/v1/map/crime?${params.join("&")}`);
}

export async function fetchTransport(
  bounds: ViewportBounds,
): Promise<GeoJSONFeatureCollection> {
  return mapFetch<GeoJSONFeatureCollection>(
    `/api/v1/map/transport?${buildBboxQuery(bounds)}`,
  );
}

export async function fetchFlood(
  bounds: ViewportBounds,
): Promise<GeoJSONFeatureCollection> {
  return mapFetch<GeoJSONFeatureCollection>(
    `/api/v1/map/flood?${buildBboxQuery(bounds)}`,
  );
}

export async function fetchFire(
  bounds: ViewportBounds,
): Promise<GeoJSONFeatureCollection> {
  return mapFetch<GeoJSONFeatureCollection>(
    `/api/v1/map/fire?${buildBboxQuery(bounds)}`,
  );
}
