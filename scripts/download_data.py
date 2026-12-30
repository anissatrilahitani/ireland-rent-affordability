"""Download the official rent, earnings and completions files."""

from __future__ import annotations

import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

SOURCES = {
    "rtb_new_tenancies.xlsx": "https://rtb.ie/wp-content/uploads/2026/12/Online-tables-New-Tenancies_final.xlsx",
    "rtb_existing_tenancies.xlsx": "https://rtb.ie/wp-content/uploads/2026/12/Online-tables-Existing-Tenancies_final.xlsx",
    "riq02.json": "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/RIQ02/JSON-stat/2.0/en",
    "ehq03.csv": "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/EHQ03/CSV/1.0/en",
    "ndq01.csv": "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/NDQ01/CSV/1.0/en",
    "ndq06.csv": "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/NDQ06/CSV/1.0/en",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Accept": "*/*",
}


def download(name: str, url: str) -> None:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = response.read()
    if len(payload) < 1000:
        raise RuntimeError(f"{name} download was too small: {len(payload)} bytes")
    (RAW / name).write_bytes(payload)
    print(f"{name}: {len(payload):,} bytes")


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        download(name, url)


if __name__ == "__main__":
    main()
