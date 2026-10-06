// OpenFreeMap's hosted Positron style: vector tiles, no account, no API key and
// no card. It replaced CARTO's raster basemap, which had started answering every
// tile request with HTTP 200 and a 256x256 PNG reading "API KEY REQUIRED" —
// byte-identical at every zoom and coordinate. Because the status was 200 the
// map never logged an error; it simply drew our data over a watermark.
export const MAP_STYLE = "https://tiles.openfreemap.org/styles/positron";

// The style JSON itself carries no `attribution` key, but its vector source is a
// TileJSON reference — MapLibre fetches https://tiles.openfreemap.org/planet at
// runtime and picks up "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" from
// there, so the default attribution control credits OSM without help from us.
// Left on rather than replaced with our own string, which only duplicated it.
// If OpenFreeMap ever drops that field the ODbL credit goes with it, so this is
// worth re-checking whenever the basemap changes.

// One opening view per country, wide enough to hold every region we carry. The
// map used to open over the Western Cape whatever the country, so the UK looked
// empty until you panned; it now opens where the data is.
export const COUNTRY_VIEWS: Record<string, { longitude: number; latitude: number; zoom: number }> = {
  // Wide enough for Cornwall in the south-west up to Hull and Blackpool.
  GB: { longitude: -2.6, latitude: 52.4, zoom: 5.6 },
};

export const DEFAULT_VIEW = COUNTRY_VIEWS.GB;
