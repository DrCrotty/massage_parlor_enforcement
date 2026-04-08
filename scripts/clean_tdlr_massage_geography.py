from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
INPUT_PATH = ROOT / "data" / "TDLR_massage_enforcement_orders.csv"
ORDERS_OUTPUT_PATH = ROOT / "data" / "TDLR_massage_enforcement_orders_geoclean.csv"
LOCATIONS_OUTPUT_PATH = ROOT / "data" / "TDLR_massage_enforcement_order_locations.csv"
CITY_COUNTS_PATH = ROOT / "data" / "TDLR_massage_orders_by_city.csv"
COUNTY_COUNTS_PATH = ROOT / "data" / "TDLR_massage_orders_by_county.csv"
ZIP_COUNTS_PATH = ROOT / "data" / "TDLR_massage_orders_by_zip.csv"


CITY_FIXES = {
    "EL PAS0": "EL PASO",
}

COUNTY_FIXES = {
    "BEXAS": "BEXAR",
    "OUT/STATE": "OUT OF STATE",
    "KILLEEN": "BELL",
}


def split_values(value: str) -> list[str]:
    return [part.strip() for part in value.split("|") if part.strip()]


def dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out


def normalize_city(value: str) -> str:
    return CITY_FIXES.get(value.strip().upper(), value.strip().upper())


def normalize_county(value: str) -> str:
    return COUNTY_FIXES.get(value.strip().upper(), value.strip().upper())


def normalize_zip(value: str) -> str:
    return value.strip()


def expand(values: list[str], target_len: int) -> list[str]:
    if not values:
        return [""] * target_len
    if len(values) >= target_len:
        return values[:target_len]
    if len(values) == 1:
        return values * target_len
    return values + [values[-1]] * (target_len - len(values))


def make_location_rows(row: dict[str, str]) -> list[dict[str, str]]:
    cities = [normalize_city(v) for v in split_values(row["City"])]
    counties = [normalize_county(v) for v in split_values(row["County"])]
    zips = [normalize_zip(v) for v in split_values(row["Zip Code"])]

    target_len = max(len(cities), len(counties), len(zips), 1)
    cities = expand(cities, target_len)
    counties = expand(counties, target_len)
    zips = expand(zips, target_len)

    locations: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for idx, (city, county, zip_code) in enumerate(zip(cities, counties, zips), start=1):
        key = (city, county, zip_code)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        locations.append(
            {
                "SourceOrderID": row["SourceOrderID"],
                "ComplaintNumber": row["ComplaintNumber"],
                "ID": row["ID"],
                "date": row["date"],
                "Name": row["Name"],
                "Company": row["Company"],
                "LicenseNumber": row["LicenseNumber"],
                "Order": row["Order"],
                "Basis for Order": row["Basis for Order"],
                "location_index": str(idx),
                "City": city,
                "County": county,
                "Zip Code": zip_code,
            }
        )
    return locations


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_summary(locations: list[dict[str, str]], field: str, output_path: Path) -> None:
    counts = Counter(location[field] for location in locations if location[field])
    rows = [{field: key, "order_count": count} for key, count in counts.most_common()]
    write_csv(output_path, [field, "order_count"], rows)


def main() -> None:
    rows = read_rows(INPUT_PATH)
    cleaned_orders: list[dict[str, str]] = []
    location_rows: list[dict[str, str]] = []

    for index, row in enumerate(rows, start=1):
        row["SourceOrderID"] = str(index)
        locations = make_location_rows(row)
        location_rows.extend(locations)

        cities = dedupe_preserve_order([location["City"] for location in locations])
        counties = dedupe_preserve_order([location["County"] for location in locations])
        zips = dedupe_preserve_order([location["Zip Code"] for location in locations])

        cleaned = dict(row)
        cleaned["City"] = " | ".join(cities)
        cleaned["County"] = " | ".join(counties)
        cleaned["Zip Code"] = " | ".join(zips)
        cleaned["PrimaryCity"] = cities[0] if cities else ""
        cleaned["PrimaryCounty"] = counties[0] if counties else ""
        cleaned["PrimaryZip"] = zips[0] if zips else ""
        cleaned["LocationCount"] = str(len(locations))
        cleaned_orders.append(cleaned)

    write_csv(
        ORDERS_OUTPUT_PATH,
        [
            "ID",
            "SourceOrderID",
            "Name",
            "Company",
            "City",
            "County",
            "Zip Code",
            "PrimaryCity",
            "PrimaryCounty",
            "PrimaryZip",
            "LocationCount",
            "date",
            "Order",
            "Basis for Order",
            "LicenseNumber",
            "ComplaintNumber",
        ],
        cleaned_orders,
    )

    write_csv(
        LOCATIONS_OUTPUT_PATH,
        [
            "ComplaintNumber",
            "SourceOrderID",
            "ID",
            "date",
            "location_index",
            "City",
            "County",
            "Zip Code",
            "Name",
            "Company",
            "LicenseNumber",
            "Order",
            "Basis for Order",
        ],
        location_rows,
    )

    build_summary(location_rows, "City", CITY_COUNTS_PATH)
    build_summary(location_rows, "County", COUNTY_COUNTS_PATH)
    build_summary(location_rows, "Zip Code", ZIP_COUNTS_PATH)

    print(f"Read {len(rows)} orders")
    print(f"Wrote {len(cleaned_orders)} cleaned orders")
    print(f"Wrote {len(location_rows)} order-location rows")


if __name__ == "__main__":
    main()
