"""Parse official tables, clean them in DuckDB, and export monitor files."""

from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
TABLEAU = ROOT / "data" / "tableau"
WEB = ROOT / "web"
OUTPUTS = ROOT / "outputs"
SQL = ROOT / "sql"

PERIOD = re.compile(r"^(\d{4})\s*Q([1-4])$")
COUNTIES = [
    "Carlow", "Cavan", "Clare", "Cork", "Donegal", "Dublin", "Galway", "Kerry",
    "Kildare", "Kilkenny", "Laois", "Leitrim", "Limerick", "Longford", "Louth",
    "Mayo", "Meath", "Monaghan", "Offaly", "Roscommon", "Sligo", "Tipperary",
    "Waterford", "Westmeath", "Wexford", "Wicklow",
]
REGIONS = {
    "Dublin": "Dublin",
    "GDA (excl Dublin)": "GDA excluding Dublin",
    "GDA (excl. Dublin)": "GDA excluding Dublin",
    "Outside GDA": "Outside GDA",
}
CITIES = {
    "Cork City Standardised Avg Rent": "Cork City",
    "Dublin City Standardised Avg Rent": "Dublin City",
    "Galway City Standardised Avg Rent": "Galway City",
    "Limerick City Standardised Avg Rent": "Limerick City",
    "Waterford City Standardised Avg Rent": "Waterford City",
}
DUBLIN_LAS = {
    "Dublin City Council",
    "Fingal County Council",
    "South Dublin County Council",
    "Dún Laoghaire Rathdown County Council",
}


def quarter_code(value: object) -> str | None:
    if value is None:
        return None
    match = PERIOD.match(str(value).strip())
    if not match:
        return None
    return f"{match.group(1)}Q{match.group(2)}"


def sheet_rows(path: Path, sheet: str) -> list[tuple]:
    workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = list(workbook[sheet].iter_rows(values_only=True))
    workbook.close()
    return rows


def number(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_national(path: Path, tenancy_type: str) -> pd.DataFrame:
    rows = sheet_rows(path, "Table 1")
    records = []
    for row in rows:
        quarter = quarter_code(row[0] if row else None)
        if not quarter:
            continue
        records.append(
            {
                "tenancy_type": tenancy_type,
                "quarter": quarter,
                "rent_index": number(row[1]),
                "standardised_rent_eur": number(row[2]),
                "qoq_pct": number(row[3]),
                "yoy_pct": number(row[4]),
            }
        )
    return pd.DataFrame(records)


def parse_region(path: Path, tenancy_type: str) -> pd.DataFrame:
    rent_rows = sheet_rows(path, "Table 4")
    yoy_rows = sheet_rows(path, "Table 6")
    headers = [str(cell).strip() if cell else "" for cell in rent_rows[1]]
    yoy_headers = [str(cell).strip() if cell else "" for cell in yoy_rows[1]]
    yoy_lookup = {}
    for row in yoy_rows:
        quarter = quarter_code(row[0] if row else None)
        if not quarter:
            continue
        for index, header in enumerate(yoy_headers):
            region = REGIONS.get(header)
            if region:
                yoy_lookup[(quarter, region)] = number(row[index])
    records = []
    for row in rent_rows:
        quarter = quarter_code(row[0] if row else None)
        if not quarter:
            continue
        for index, header in enumerate(headers):
            region = REGIONS.get(header)
            if not region:
                continue
            records.append(
                {
                    "tenancy_type": tenancy_type,
                    "quarter": quarter,
                    "region": region,
                    "standardised_rent_eur": number(row[index]),
                    "yoy_pct": yoy_lookup.get((quarter, region)),
                }
            )
    return pd.DataFrame(records)


def parse_county(path: Path, tenancy_type: str) -> pd.DataFrame:
    rent_rows = sheet_rows(path, "Table 16")
    yoy_rows = sheet_rows(path, "Table 18")
    headers = [str(cell).strip() if cell else "" for cell in rent_rows[1]]
    yoy_headers = [str(cell).strip() if cell else "" for cell in yoy_rows[1]]
    yoy_lookup = {}
    for row in yoy_rows:
        quarter = quarter_code(row[0] if row else None)
        if not quarter:
            continue
        for index, header in enumerate(yoy_headers):
            if header in COUNTIES:
                yoy_lookup[(quarter, header)] = number(row[index])
    records = []
    for row in rent_rows:
        quarter = quarter_code(row[0] if row else None)
        if not quarter:
            continue
        for index, header in enumerate(headers):
            if header not in COUNTIES:
                continue
            records.append(
                {
                    "tenancy_type": tenancy_type,
                    "quarter": quarter,
                    "county": header,
                    "standardised_rent_eur": number(row[index]),
                    "yoy_pct": yoy_lookup.get((quarter, header)),
                }
            )
    return pd.DataFrame(records)


def parse_city(path: Path, tenancy_type: str) -> pd.DataFrame:
    rows = sheet_rows(path, "Table 8")
    headers = [str(cell).strip() if cell else "" for cell in rows[1]]
    records = []
    for row in rows:
        quarter = quarter_code(row[0] if row else None)
        if not quarter:
            continue
        for index, header in enumerate(headers):
            city = CITIES.get(header)
            if not city:
                continue
            records.append(
                {
                    "tenancy_type": tenancy_type,
                    "quarter": quarter,
                    "city": city,
                    "standardised_rent_eur": number(row[index]),
                }
            )
    return pd.DataFrame(records)


def parse_earnings() -> pd.DataFrame:
    frame = pd.read_csv(RAW / "ehq03.csv")
    keep = frame[
        (frame["Statistic Label"] == "Average Weekly Earnings")
        & (frame["Economic Sector NACE Rev 2"] == "All NACE economic sectors")
        & (frame["Type of Employee"] == "All employees")
    ][["Quarter", "VALUE"]].rename(columns={"Quarter": "quarter", "VALUE": "weekly_earnings_eur"})
    return keep.dropna()


def parse_completions() -> tuple[pd.DataFrame, pd.DataFrame]:
    national = pd.read_csv(RAW / "ndq01.csv")
    national = national[
        (national["STATISTIC Label"] == "New Dwelling Completions")
        & (national["Type of House"] == "All house types")
    ][["Quarter", "VALUE"]].rename(columns={"Quarter": "quarter", "VALUE": "completions"})
    local = pd.read_csv(RAW / "ndq06.csv")
    local = local[local["Type of House"] == "All house types"][
        ["Quarter", "Local Authority", "VALUE"]
    ].rename(columns={"Quarter": "quarter", "Local Authority": "local_authority", "VALUE": "completions"})
    return national.dropna(), local.dropna()


def riq02_county_check() -> pd.DataFrame:
    payload = json.loads((RAW / "riq02.json").read_text(encoding="utf-8"))
    dims = payload["id"]
    sizes = payload["size"]
    values = payload["value"]
    labels = {
        dim: payload["dimension"][dim]["category"]["label"]
        for dim in dims
    }
    indexes = {
        dim: {code: pos for pos, code in enumerate(payload["dimension"][dim]["category"]["index"])}
        if isinstance(payload["dimension"][dim]["category"]["index"], list)
        else payload["dimension"][dim]["category"]["index"]
        for dim in dims
    }
    # JSON-stat category index may be a dict of code -> position.
    records = []
    quarter_dim, bed_dim, type_dim, place_dim = dims[1], dims[2], dims[3], dims[4]
    latest = list(labels[quarter_dim].keys())[-1]
    bed_code = next(code for code, label in labels[bed_dim].items() if label == "All bedrooms")
    type_code = next(code for code, label in labels[type_dim].items() if label == "All property types")
    place_codes = {code: label for code, label in labels[place_dim].items() if label in COUNTIES}
    q_pos = indexes[quarter_dim][latest]
    b_pos = indexes[bed_dim][bed_code]
    t_pos = indexes[type_dim][type_code]
    for code, county in place_codes.items():
        p_pos = indexes[place_dim][code]
        flat = (
            ((0 * sizes[1] + q_pos) * sizes[2] + b_pos) * sizes[3] + t_pos
        ) * sizes[4] + p_pos
        value = values[flat] if isinstance(values, list) else values.get(str(flat))
        records.append({"county": county, "riq02_quarter": latest, "riq02_average_rent_eur": value})
    return pd.DataFrame(records)


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


def run_sql(connection: duckdb.DuckDBPyConnection, filename: str) -> None:
    connection.execute((SQL / filename).read_text(encoding="utf-8"))


def main() -> None:
    for folder in (PROCESSED, TABLEAU, WEB, OUTPUTS):
        folder.mkdir(parents=True, exist_ok=True)

    new_path = RAW / "rtb_new_tenancies.xlsx"
    existing_path = RAW / "rtb_existing_tenancies.xlsx"
    national = pd.concat(
        [parse_national(new_path, "new"), parse_national(existing_path, "existing")],
        ignore_index=True,
    )
    region = pd.concat(
        [parse_region(new_path, "new"), parse_region(existing_path, "existing")],
        ignore_index=True,
    )
    county = pd.concat(
        [parse_county(new_path, "new"), parse_county(existing_path, "existing")],
        ignore_index=True,
    )
    city = pd.concat(
        [parse_city(new_path, "new"), parse_city(existing_path, "existing")],
        ignore_index=True,
    )
    earnings = parse_earnings()
    completions_national, completions_la = parse_completions()

    staging = PROCESSED / "staging"
    staging.mkdir(parents=True, exist_ok=True)
    write_csv(national, staging / "national.csv")
    write_csv(region, staging / "region.csv")
    write_csv(county, staging / "county.csv")
    write_csv(city, staging / "city.csv")
    write_csv(earnings, staging / "earnings.csv")
    write_csv(completions_national, staging / "completions_national.csv")
    write_csv(completions_la, staging / "completions_la.csv")

    db_path = PROCESSED / "rent.duckdb"
    if db_path.exists():
        db_path.unlink()
    connection = duckdb.connect(str(db_path))
    connection.execute(f"CREATE TABLE staging_national AS SELECT * FROM read_csv_auto('{(staging / 'national.csv').as_posix()}')")
    connection.execute(f"CREATE TABLE staging_region AS SELECT * FROM read_csv_auto('{(staging / 'region.csv').as_posix()}')")
    connection.execute(f"CREATE TABLE staging_county AS SELECT * FROM read_csv_auto('{(staging / 'county.csv').as_posix()}')")
    connection.execute(f"CREATE TABLE staging_city AS SELECT * FROM read_csv_auto('{(staging / 'city.csv').as_posix()}')")
    connection.execute(f"CREATE TABLE staging_earnings AS SELECT * FROM read_csv_auto('{(staging / 'earnings.csv').as_posix()}')")
    connection.execute(f"CREATE TABLE staging_completions_national AS SELECT * FROM read_csv_auto('{(staging / 'completions_national.csv').as_posix()}')")
    connection.execute(f"CREATE TABLE staging_completions_la AS SELECT * FROM read_csv_auto('{(staging / 'completions_la.csv').as_posix()}')")
    run_sql(connection, "01_clean.sql")
    run_sql(connection, "02_analysis.sql")

    national_out = connection.execute(
        """
        SELECT tenancy_type, quarter, rent_index, standardised_rent_eur, qoq_pct, yoy_pct
        FROM rent_national
        ORDER BY tenancy_type, quarter
        """
    ).df()
    region_out = connection.execute(
        """
        SELECT tenancy_type, quarter, region, standardised_rent_eur, yoy_pct
        FROM rent_region
        ORDER BY tenancy_type, quarter, region
        """
    ).df()
    county_out = connection.execute(
        """
        SELECT tenancy_type, quarter, county, standardised_rent_eur, yoy_pct
        FROM rent_county
        ORDER BY tenancy_type, quarter, county
        """
    ).df()
    city_out = connection.execute(
        """
        SELECT tenancy_type, quarter, city, standardised_rent_eur
        FROM rent_city
        ORDER BY tenancy_type, quarter, city
        """
    ).df()
    afford_out = connection.execute(
        """
        SELECT tenancy_type, quarter, standardised_rent_eur, yoy_pct,
               weekly_earnings_eur, monthly_earnings_eur, rent_share
        FROM national_affordability
        ORDER BY tenancy_type, quarter
        """
    ).df()
    county_latest = connection.execute(
        """
        SELECT *
        FROM county_latest
        ORDER BY new_rent_eur DESC
        """
    ).df()
    region_latest = connection.execute("SELECT * FROM region_latest ORDER BY new_rent_eur DESC").df()
    completions_out = connection.execute(
        """
        SELECT n.quarter, n.completions, d.dublin_completions,
               d.dublin_completions * 1.0 / n.completions AS dublin_share
        FROM completions_national n
        LEFT JOIN dublin_completions d USING (quarter)
        ORDER BY n.quarter
        """
    ).df()
    la_latest = connection.execute(
        """
        SELECT local_authority, completions
        FROM completions_la
        WHERE quarter = (SELECT MAX(quarter) FROM completions_la)
          AND local_authority <> 'Ireland'
        ORDER BY completions DESC
        """
    ).df()

    latest_new = national_out[(national_out.tenancy_type == "new")].iloc[-1]
    latest_existing = national_out[(national_out.tenancy_type == "existing")].iloc[-1]
    latest_afford_new = afford_out[afford_out.tenancy_type == "new"].iloc[-1]
    latest_afford_existing = afford_out[afford_out.tenancy_type == "existing"].iloc[-1]
    latest_completion = completions_out.dropna(subset=["completions"]).iloc[-1]
    dublin_county = county_latest[county_latest.county == "Dublin"].iloc[0]
    donegal = county_latest[county_latest.county == "Donegal"].iloc[0]
    galway = county_latest[county_latest.county == "Galway"].iloc[0]
    outside = region_latest[region_latest.region == "Outside GDA"].iloc[0]
    dublin_city = city_out[
        (city_out.tenancy_type == "new")
        & (city_out.quarter == latest_new.quarter)
        & (city_out.city == "Dublin City")
    ].iloc[0]

    checks = {
        "national_new_rent": round(float(latest_new.standardised_rent_eur), 2),
        "national_new_yoy": round(float(latest_new.yoy_pct), 1),
        "dublin_new_rent": round(float(dublin_county.new_rent_eur), 2),
        "dublin_new_yoy": round(float(dublin_county.new_yoy_pct), 1),
        "outside_gda_new_yoy": round(float(outside.new_yoy_pct), 1),
        "dublin_existing_rent": round(float(dublin_county.existing_rent_eur), 2),
        "dublin_city_new_rent": round(float(dublin_city.standardised_rent_eur), 2),
        "donegal_new_rent": round(float(donegal.new_rent_eur), 2),
        "completions_latest": int(latest_completion.completions),
        "dublin_completion_share": round(float(latest_completion.dublin_share), 3),
    }
    expected = {
        "national_new_rent": 1952.94,
        "national_new_yoy": 12.8,
        "dublin_new_rent": 2449.33,
        "dublin_new_yoy": 10.4,
        "outside_gda_new_yoy": 17.9,
        "dublin_existing_rent": 2008.39,
        "dublin_city_new_rent": 2383.73,
        "donegal_new_rent": 1087.11,
        "completions_latest": 10154,
    }
    failures = []
    for key, value in expected.items():
        actual = checks[key]
        if isinstance(value, float):
            if abs(actual - value) > 0.02:
                failures.append(f"{key}: got {actual}, expected {value}")
        elif actual != value:
            failures.append(f"{key}: got {actual}, expected {value}")
    if abs(checks["dublin_completion_share"] - 0.37) > 0.015:
        failures.append(f"dublin_completion_share: got {checks['dublin_completion_share']}")
    if failures:
        raise SystemExit("Validation failed:\n" + "\n".join(failures))

    riq = riq02_county_check()
    write_csv(riq, OUTPUTS / "riq02_county_check.csv")

    write_csv(national_out, TABLEAU / "national_rent.csv")
    write_csv(region_out, TABLEAU / "region_rent.csv")
    write_csv(county_latest, TABLEAU / "county_latest.csv")
    write_csv(afford_out, TABLEAU / "national_affordability.csv")
    write_csv(completions_out, TABLEAU / "completions.csv")
    write_csv(county_out, PROCESSED / "county_rent.csv")
    write_csv(city_out, PROCESSED / "city_rent.csv")

    summary = {
        "asOfRent": str(latest_new.quarter),
        "asOfCompletions": str(latest_completion.quarter),
        "nationalNewRent": round(float(latest_new.standardised_rent_eur), 2),
        "nationalNewYoy": round(float(latest_new.yoy_pct), 1),
        "nationalExistingRent": round(float(latest_existing.standardised_rent_eur), 2),
        "nationalExistingYoy": round(float(latest_existing.yoy_pct), 1),
        "dublinNewRent": round(float(dublin_county.new_rent_eur), 2),
        "dublinExistingRent": round(float(dublin_county.existing_rent_eur), 2),
        "dublinCityNewRent": round(float(dublin_city.standardised_rent_eur), 2),
        "donegalNewRent": round(float(donegal.new_rent_eur), 2),
        "galwayNewYoy": round(float(galway.new_yoy_pct), 1),
        "outsideGdaNewYoy": round(float(outside.new_yoy_pct), 1),
        "weeklyEarnings": round(float(latest_afford_new.weekly_earnings_eur), 2),
        "monthlyEarnings": round(float(latest_afford_new.monthly_earnings_eur), 2),
        "nationalNewShare": float(latest_afford_new.rent_share),
        "nationalExistingShare": float(latest_afford_existing.rent_share),
        "dublinNewShare": float(dublin_county.new_rent_share),
        "completions": int(latest_completion.completions),
        "completionsYoyBase": int(
            completions_out.loc[completions_out.quarter == "2025Q3", "completions"].iloc[0]
        ),
        "dublinCompletions": int(latest_completion.dublin_completions),
        "dublinCompletionShare": round(float(latest_completion.dublin_share), 4),
        "riq02Quarter": str(riq.riq02_quarter.iloc[0]),
    }
    (OUTPUTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    payload = {
        "summary": summary,
        "national": national_out.to_dict(orient="records"),
        "region": region_out.to_dict(orient="records"),
        "countySeries": county_out.to_dict(orient="records"),
        "countyLatest": county_latest.to_dict(orient="records"),
        "city": city_out.to_dict(orient="records"),
        "affordability": afford_out.to_dict(orient="records"),
        "completions": completions_out.to_dict(orient="records"),
        "localAuthorities": la_latest.head(12).to_dict(orient="records"),
        "regionLatest": region_latest.to_dict(orient="records"),
    }
    (WEB / "data.js").write_text(
        "window.RENT_DATA = " + json.dumps(payload, default=float) + ";\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=2))
    connection.close()


if __name__ == "__main__":
    main()
