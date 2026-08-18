"""
Find South African municipal valuation rolls published as open ArcGIS services.

Municipal open data is not catalogued anywhere central, and guessing municipal
hostnames is how the two dead ends in valuation_roll.py were found. Searching the
ArcGIS Online catalogue works far better: it returns services regardless of which
municipality hosts them.

This script searches, then probes every candidate layer for the three things a
source actually needs — a market-value column, usable geometry, and enough rows
to matter — and prints the ones that qualify.

    PYTHONPATH=src/backend python scripts/discover_valuation_rolls.py
    PYTHONPATH=src/backend python scripts/discover_valuation_rolls.py --min-rows 500

Re-run periodically. More municipalities publish over time, and each new one that
qualifies is a MUNICIPALITIES entry in valuation_roll.py rather than new code.
"""

import argparse
import json
import urllib.parse
import urllib.request

SEARCH_URL = "https://www.arcgis.com/sharing/rest/search"

QUERIES = [
    '"valuation roll"',
    "valuation roll South Africa",
    "municipal valuation South Africa",
    "general valuation municipality",
    "property valuation municipality Western Cape",
    "valuation erf South Africa",
    "waardasierol",  # Afrikaans
    "supplementary valuation municipality",
]

# A layer qualifies only if a field name contains one of these.
VALUE_TOKENS = ("market_value", "marketvalue", "market value", "waarde", "total_valuation")

# Sources already wired up; reported separately so the list reads as "new".
KNOWN = {
    "Oudtshoorn_Valuation_Spatial",
    "MB-Valuations",
    "HLM_Property_Valuation",
    "TWK_Public_Viewer",
}

# South African ArcGIS Online orgs surface on these tile hosts; used only to skip
# the many overseas "valuation roll" hits (New Zealand councils dominate the term).
SA_HINTS = (
    "south africa",
    "western cape",
    "eastern cape",
    "kwazulu",
    "gauteng",
    "limpopo",
    "mpumalanga",
    "northern cape",
    "free state",
    "north west",
    "municipality",
    "munisipaliteit",
    "erf",
    "sg21",
    "cadastr",
)


def fetch(url: str, timeout: int = 45):
    try:
        return json.load(urllib.request.urlopen(url, timeout=timeout))
    except Exception as exc:
        return {"error": str(exc)[:80]}


def search(query: str, num: int = 50) -> list[dict]:
    url = f"{SEARCH_URL}?" + urllib.parse.urlencode(
        {"q": query, "f": "json", "num": num, "sortField": "numviews", "sortOrder": "desc"}
    )
    return fetch(url).get("results", [])


def layer_count(base: str, layer_id) -> int | None:
    params = urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"})
    return fetch(f"{base}/{layer_id}/query?{params}").get("count")


def probe(url: str) -> list[dict]:
    """Return every layer on a service that carries a market-value column."""
    service = fetch(f"{url}?f=json")
    if "error" in service:
        return []

    qualifying = []
    for layer in service.get("layers", []) + service.get("tables", []):
        meta = fetch(f"{url}/{layer['id']}?f=json")
        if "error" in meta:
            continue
        fields = [f["name"] for f in meta.get("fields", [])]
        value_fields = [f for f in fields if any(t in f.lower() for t in VALUE_TOKENS)]
        if not value_fields:
            continue
        qualifying.append(
            {
                "layer_id": layer["id"],
                "layer_name": layer["name"],
                "geometry": meta.get("geometryType"),
                "rows": layer_count(url, layer["id"]),
                "value_fields": value_fields,
                "has_sg_code": any("sg" in f.lower() for f in fields),
                "personal_fields": [
                    f
                    for f in fields
                    if any(t in f.lower() for t in ("owner", "account", "indigent", "balance"))
                ],
            }
        )
    return qualifying


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-rows", type=int, default=200)
    args = parser.parse_args()

    candidates: dict[str, dict] = {}
    for query in QUERIES:
        for item in search(query):
            url = item.get("url")
            if not url or "FeatureServer" not in url and "MapServer" not in url:
                continue
            blob = f"{item.get('title', '')} {item.get('owner', '')} {item.get('snippet', '') or ''}".lower()
            if not any(h in blob for h in SA_HINTS):
                continue
            candidates[url] = item

    print(f"probing {len(candidates)} candidate services...\n")
    usable, rejected = [], []
    for url, item in candidates.items():
        for layer in probe(url):
            record = {**layer, "title": item["title"], "owner": item["owner"], "url": url}
            known = any(k in url for k in KNOWN)
            if layer["geometry"] and (layer["rows"] or 0) >= args.min_rows and not known:
                usable.append(record)
            elif not known:
                rejected.append(record)

    print("=" * 78)
    print("USABLE — has values, geometry and enough rows")
    print("=" * 78)
    for r in sorted(usable, key=lambda x: -(x["rows"] or 0)):
        print(f"\n{r['title']}  ({r['owner']})")
        print(f"  layer [{r['layer_id']}] {r['layer_name']} · {r['rows']:,} rows · {r['geometry']}")
        print(f"  value fields: {r['value_fields']}  sg_code: {r['has_sg_code']}")
        if r["personal_fields"]:
            print(f"  ⚠ personal columns present (exclude these): {r['personal_fields'][:4]}")
        print(f"  {r['url']}")

    print("\n" + "=" * 78)
    print("REJECTED — values present but no geometry, or too few rows")
    print("=" * 78)
    for r in sorted(rejected, key=lambda x: -(x["rows"] or 0))[:15]:
        why = "no geometry" if not r["geometry"] else f"only {r['rows']} rows"
        print(f"  {r['title'][:40]:40} [{r['layer_id']}] {why}")


if __name__ == "__main__":
    main()
