export interface GeoJSONFeatureCollection {
  type: "FeatureCollection";
  features: GeoJSONFeature[];
}

interface GeoJSONFeature {
  type: "Feature";
  geometry: PointGeometry | PolygonGeometry;
  properties: Record<string, unknown>;
}

interface PointGeometry {
  type: "Point";
  coordinates: [number, number];
}

interface LineStringGeometry {
  type: "LineString";
  coordinates: number[][];
}

interface PolygonGeometry {
  type: "MultiPolygon";
  coordinates: number[][][][];
}

export interface PropertyFeature {
  type: "Feature";
  geometry: PointGeometry;
  properties: {
    id: string;
    type: string;
    bedrooms: number | null;
    bathrooms: number | null;
    erf_size: number | null;
    floor_area: number | null;
    h3: string | null;
    location_accuracy: string | null;
  };
}

export interface AmenityFeature {
  type: "Feature";
  geometry: PointGeometry;
  properties: {
    id: string;
    type: string;
    name: string;
    category: string;
  };
}

export interface SuburbBoundary {
  code: string;
  name: string;
  geometry: PolygonGeometry;
}

export interface CrimeFeature {
  type: "Feature";
  geometry: PolygonGeometry;
  properties: {
    code: string;
    name: string;
    total: number;
    category: string | null;
    year: number | null;
  };
}

export interface TransportFeature {
  type: "Feature";
  geometry: PointGeometry;
  properties: {
    id: string;
    type: string;
    name: string | null;
  };
}

export interface FloodFeature {
  type: "Feature";
  geometry: LineStringGeometry | PolygonGeometry;
  properties: {
    type: "watercourse" | "waterbody";
    name: string | null;
    description: string | null;
    catchment: string | null;
  };
}

export interface MapFilters {
  propertyType: string | null;
  minPrice: number | null;
  maxPrice: number | null;
  amenityType: string | null;
  amenityCategory: string | null;
}

export interface ViewportBounds {
  sw_lat: number;
  sw_lng: number;
  ne_lat: number;
  ne_lng: number;
}

export interface MapLayer {
  id: string;
  label: string;
  visible: boolean;
}
