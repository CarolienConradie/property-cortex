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

export interface MapFilters {
  propertyType: string | null;
  minPrice: number | null;
  maxPrice: number | null;
  amenityType: string | null;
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
