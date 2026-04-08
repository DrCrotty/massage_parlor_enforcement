from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
LOCATIONS_PATH = ROOT / "data" / "TDLR_massage_enforcement_order_locations.csv"
ZCTA_PATH = ROOT / "data" / "census_zcta" / "2024_Gaz_zcta_national.txt"
OUTPUT_PATH = ROOT / "docs" / "data" / "map-data.json"


def parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%m/%d/%Y")


def read_locations() -> list[dict[str, str]]:
    with LOCATIONS_PATH.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["date_obj"] = parse_date(row["date"])
        row["order_key"] = "||".join(
            [
                row["SourceOrderID"],
            ]
        )
    return rows


def read_zcta_centroids() -> dict[str, tuple[float, float]]:
    with ZCTA_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        field_map = {field.strip(): field for field in reader.fieldnames or []}
        out: dict[str, tuple[float, float]] = {}
        for row in reader:
            geoid = row[field_map["GEOID"]].strip()
            lat = float(row[field_map["INTPTLAT"]].strip())
            lon = float(row[field_map["INTPTLONG"]].strip())
            out[geoid] = (lat, lon)
    return out


def summarize_case_locations(rows: list[dict[str, str]], mode: str) -> str:
    if mode == "zip":
        parts = sorted({row["Zip Code"] for row in rows if row["Zip Code"]})
        return ", ".join(parts)
    if mode == "city":
        parts = sorted({row["Zip Code"] for row in rows if row["Zip Code"]})
        return ", ".join(parts)
    parts = sorted({f'{row["City"]} ({row["Zip Code"]})' for row in rows if row["City"] and row["Zip Code"]})
    return "; ".join(parts)


def centroid_for_rows(rows: list[dict[str, str]], zcta_centroids: dict[str, tuple[float, float]]) -> tuple[float, float] | None:
    coords = []
    for zip_code in sorted({row["Zip Code"] for row in rows if row["Zip Code"]}):
        coord = zcta_centroids.get(zip_code)
        if coord:
            coords.append(coord)
    if not coords:
        return None
    lat = sum(coord[0] for coord in coords) / len(coords)
    lon = sum(coord[1] for coord in coords) / len(coords)
    return (lat, lon)


def build_fallback_centroids(
    locations: list[dict[str, str]], zcta_centroids: dict[str, tuple[float, float]]
) -> tuple[dict[str, tuple[float, float]], dict[str, tuple[float, float]]]:
    city_rows: dict[str, list[dict[str, str]]] = defaultdict(list)
    county_rows: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in locations:
        city_rows[row["City"]].append(row)
        county_rows[row["County"]].append(row)

    city_centroids = {
        city: centroid
        for city, rows in city_rows.items()
        if (centroid := centroid_for_rows(rows, zcta_centroids)) is not None
    }
    county_centroids = {
        county: centroid
        for county, rows in county_rows.items()
        if (centroid := centroid_for_rows(rows, zcta_centroids)) is not None
    }
    return city_centroids, county_centroids


def build_units(
    locations: list[dict[str, str]],
    zcta_centroids: dict[str, tuple[float, float]],
    mode: str,
    field: str,
    city_fallbacks: dict[str, tuple[float, float]],
    county_fallbacks: dict[str, tuple[float, float]],
) -> tuple[list[dict[str, object]], list[str]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in locations:
        key = row[field].strip()
        if key:
            grouped[key].append(row)

    units: list[dict[str, object]] = []
    missing_coords: list[str] = []
    for name, rows in sorted(grouped.items()):
        centroid = centroid_for_rows(rows, zcta_centroids)
        if centroid is None and mode == "zip":
            first_row = rows[0]
            centroid = city_fallbacks.get(first_row["City"]) or county_fallbacks.get(first_row["County"])
        if centroid is None:
            missing_coords.append(name)
            continue

        by_order: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in rows:
            by_order[row["order_key"]].append(row)

        cases = []
        for _, complaint_rows in by_order.items():
            lead = max(complaint_rows, key=lambda row: row["date_obj"])
            cases.append(
                {
                    "complaintNumber": lead["ComplaintNumber"],
                    "sourceOrderId": lead["SourceOrderID"],
                    "date": lead["date"],
                    "dateIso": lead["date_obj"].strftime("%Y-%m-%d"),
                    "name": lead["Name"],
                    "company": lead["Company"],
                    "licenseNumber": lead["LicenseNumber"],
                    "order": lead["Order"],
                    "basisForOrder": lead["Basis for Order"],
                    "locationSummary": summarize_case_locations(complaint_rows, mode),
                }
            )

        cases.sort(key=lambda item: item["dateIso"], reverse=True)
        units.append(
            {
                "name": name,
                "lat": round(centroid[0], 6),
                "lon": round(centroid[1], 6),
                "orderCount": len(cases),
                "cases": cases,
            }
        )

    units.sort(key=lambda item: (-item["orderCount"], item["name"]))
    return units, missing_coords


def main() -> None:
    locations = read_locations()
    zcta_centroids = read_zcta_centroids()
    city_fallbacks, county_fallbacks = build_fallback_centroids(locations, zcta_centroids)

    city_units, city_missing = build_units(locations, zcta_centroids, "city", "City", city_fallbacks, county_fallbacks)
    county_units, county_missing = build_units(locations, zcta_centroids, "county", "County", city_fallbacks, county_fallbacks)
    zip_units, zip_missing = build_units(locations, zcta_centroids, "zip", "Zip Code", city_fallbacks, county_fallbacks)

    payload = {
        "generatedAt": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "summary": {
            "orders": len({row["order_key"] for row in locations}),
            "orderLocations": len(locations),
            "cityUnits": len(city_units),
            "countyUnits": len(county_units),
            "zipUnits": len(zip_units),
        },
        "units": {
            "city": city_units,
            "county": county_units,
            "zip": zip_units,
        },
        "missingCoordinates": {
            "city": city_missing,
            "county": county_missing,
            "zip": zip_missing,
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"Wrote {OUTPUT_PATH}")
    print(f"City units: {len(city_units)}")
    print(f"County units: {len(county_units)}")
    print(f"ZIP units: {len(zip_units)}")
    print(f"Missing coordinates: city={len(city_missing)} county={len(county_missing)} zip={len(zip_missing)}")


if __name__ == "__main__":
    main()
