// Shared amenity-category palette used by the map layer (deck.gl rgb tuples)
// and the legend/filter chips (CSS rgb()). Keys match the `category` field
// emitted by the /map/amenities endpoint; near-synonyms are folded together.

export type RGB = [number, number, number];

export interface AmenityCategory {
  key: string;
  label: string;
  rgb: RGB;
  aliases?: string[];
}

export const AMENITY_CATEGORIES: AmenityCategory[] = [
  { key: "education", label: "Education", rgb: [129, 140, 248] },
  { key: "healthcare", label: "Healthcare", rgb: [248, 113, 113], aliases: ["emergency"] },
  { key: "dining", label: "Food & Drink", rgb: [251, 191, 36], aliases: ["food_drink"] },
  { key: "shopping", label: "Shopping", rgb: [192, 132, 252], aliases: ["shop"] },
  { key: "leisure", label: "Leisure", rgb: [52, 211, 153], aliases: ["recreation"] },
  { key: "beach", label: "Beach", rgb: [34, 211, 238] },
  { key: "financial", label: "Financial", rgb: [56, 189, 248] },
  { key: "accommodation", label: "Accommodation", rgb: [244, 114, 182] },
  { key: "automotive", label: "Automotive", rgb: [251, 146, 60] },
  { key: "services", label: "Services", rgb: [148, 163, 184] },
  { key: "other", label: "Other", rgb: [100, 116, 139] },
];

const OTHER_RGB: RGB = [100, 116, 139];

// category key (or alias) -> canonical entry
const BY_KEY: Record<string, AmenityCategory> = {};
for (const c of AMENITY_CATEGORIES) {
  BY_KEY[c.key] = c;
  for (const a of c.aliases ?? []) BY_KEY[a] = c;
}

export function amenityRgb(category: string | null | undefined): RGB {
  if (!category) return OTHER_RGB;
  return BY_KEY[category.toLowerCase()]?.rgb ?? OTHER_RGB;
}

export function rgbCss([r, g, b]: RGB, alpha = 1): string {
  return alpha === 1 ? `rgb(${r}, ${g}, ${b})` : `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
