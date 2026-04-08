from __future__ import annotations

import csv
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RAW_PATH = ROOT / "data" / "TDLR_massage_enforcement_raw.txt"
OUTPUT_PATH = ROOT / "data" / "TDLR_massage_enforcement_orders.csv"

HEADER_LINES = {
    "Name and Location",
    "Order",
    "Basis for Order",
}


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("unknown", b"", 0, 1, f"Unable to decode {path}")


def normalize_line(line: str) -> str:
    return (
        line.replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .strip()
    )


def unique_join(values: list[str]) -> str:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        cleaned = re.sub(r"\s+", " ", value).strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return " | ".join(ordered)


def parse_metadata(meta_lines: list[str]) -> dict[str, str]:
    names: list[str] = []
    companies: list[str] = []
    cities: list[str] = []
    counties: list[str] = []
    zips: list[str] = []
    license_number = ""

    for raw_line in meta_lines:
        line = normalize_line(raw_line)
        if not line or line in HEADER_LINES:
            continue

        if line.startswith("Company:"):
            companies.append(line.split(":", 1)[1].strip())
            continue
        if line.startswith("City:"):
            cities.append(line.split(":", 1)[1].strip())
            continue
        if line.startswith("County:"):
            counties.append(line.split(":", 1)[1].strip())
            continue
        if line.startswith("Zip Code:"):
            zips.append(line.split(":", 1)[1].strip())
            continue
        if line.startswith("License"):
            license_number = line.split(":", 1)[1].strip()
            continue

        names.append(line)

    return {
        "Name": unique_join(names),
        "Company": unique_join(companies),
        "City": unique_join(cities),
        "County": unique_join(counties),
        "Zip Code": unique_join(zips),
        "LicenseNumber": license_number,
    }


def parse_records(text: str) -> list[dict[str, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    records: list[dict[str, str]] = []
    meta_lines: list[str] = []
    i = 0

    while i < len(lines):
        line = normalize_line(lines[i])

        if not line or line in HEADER_LINES:
            i += 1
            continue

        complaint_match = re.match(r"^Complaint\s+#\s*(.+)$", line)
        if not complaint_match:
            meta_lines.append(lines[i])
            i += 1
            continue

        complaint_number = complaint_match.group(1).strip()
        i += 1

        while i < len(lines) and not normalize_line(lines[i]):
            i += 1

        if i >= len(lines):
            raise ValueError(f"Missing date after complaint {complaint_number}")

        date_line = normalize_line(lines[i])
        date_match = re.match(r"^Date:\s*(.+)$", date_line)
        if not date_match:
            raise ValueError(
                f"Expected Date line after complaint {complaint_number}, found: {date_line}"
            )
        date_value = date_match.group(1).strip()
        i += 1

        body_lines: list[str] = []
        while i < len(lines) and len(body_lines) < 2:
            candidate = normalize_line(lines[i])
            if candidate:
                body_lines.append(candidate)
            i += 1

        metadata = parse_metadata(meta_lines)
        records.append(
            {
                "ID": "",
                **metadata,
                "date": date_value,
                "Order": body_lines[0] if body_lines else "",
                "Basis for Order": body_lines[1] if len(body_lines) > 1 else "",
                "ComplaintNumber": complaint_number,
            }
        )
        meta_lines = []

    return records


def write_csv(records: list[dict[str, str]], output_path: Path) -> None:
    fieldnames = [
        "ID",
        "Name",
        "Company",
        "City",
        "County",
        "Zip Code",
        "date",
        "Order",
        "Basis for Order",
        "LicenseNumber",
        "ComplaintNumber",
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def main() -> None:
    text = read_text(RAW_PATH)
    records = parse_records(text)
    write_csv(records, OUTPUT_PATH)

    print(f"Parsed {len(records)} records")
    print(f"Wrote CSV to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
