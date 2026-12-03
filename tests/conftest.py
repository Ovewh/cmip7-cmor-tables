"""Shared helpers for the AeroCom Phase 4 (AEROCOM4) table tests.

Run from the repository root:

    pixi exec --spec cmor=3.15.1 --spec python=3.13 --spec netcdf4 --spec pytest pytest tests
"""

import csv
import json
import re
import urllib.request
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TABLES_DIR = REPO_ROOT / "tables"
AEROCOM4_DIR = TABLES_DIR / "aerocom4"
REQUEST_CSV = AEROCOM4_DIR / "AeroCom-Phase4-outputrequest-CTRL2026.csv"
MAPPING_CSV = AEROCOM4_DIR / "aerocom4_mapping.csv"
SPLIT_VIEW = REPO_ROOT / "tables-cvs" / "split-view"

AEROCOM4_REALMS = ("aerosol", "atmos", "atmosChem")
MAPPING_COLUMNS = ["csv_row", "aerocom_name", "action", "table", "branded_key", "frequency"]
MAPPING_ACTIONS = {"cmip7", "cmip7-alias", "derive", "new"}

# Layout of the AeroCom request CSV: 5 header records, then one record per variable.
CSV_FIRST_DATA_ROW = 6  # 1-based record number in csv.reader output
COL_NAME, COL_STDNAME, COL_UNITS, COL_DIMS = 0, 2, 3, 5
COL_FIRST_ANALYSIS = 13  # per-analysis request columns run from here to the end

# Request codes in the analysis columns -> (CMIP frequency, instantaneous?)
REQUEST_CODES = {
    "M": ("mon", False),
    "m": ("mon", False),
    "D": ("day", False),
    "3H": ("3hr", False),
    "3H (or at least daily)": ("3hr", False),
    "3H-INST": ("3hr", True),
}

CF_TABLE_URL = "https://cfconventions.org/Data/cf-standard-names/current/src/cf-standard-name-table.xml"


def load_json_strict(path):
    """Load JSON, failing on duplicate keys (json.load silently keeps the last one)."""

    def no_duplicates(pairs):
        keys = [k for k, _ in pairs]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        if dupes:
            raise ValueError(f"{path}: duplicate keys {dupes}")
        return dict(pairs)

    with open(path) as fh:
        return json.load(fh, object_pairs_hook=no_duplicates)


def aerocom4_table_paths():
    return sorted(TABLES_DIR.glob("AEROCOM4_*.json"))


def split_branded_key(key):
    """'od440aer_tavg-u-hxy-u' -> ('od440aer', 'tavg', 'u', 'hxy', 'u')."""
    out_name, labels = key.split("_", 1)
    return (out_name, *labels.split("-"))


def request_rows():
    """Non-coordinate variable records of the AeroCom request CSV.

    Returns a list of dicts with the 1-based record number, the CSV fields used
    by the tests and the parsed requests as a set of (frequency, instantaneous).
    """
    with open(REQUEST_CSV, newline="") as fh:
        records = list(csv.reader(fh))
    rows = []
    for number, rec in enumerate(records, start=1):
        if number < CSV_FIRST_DATA_ROW or not rec or not rec[COL_NAME].strip():
            continue
        if rec[COL_DIMS].strip() == "Coordinate":
            continue
        requests = set()
        for cell in rec[COL_FIRST_ANALYSIS:]:
            cell = cell.strip()
            if cell:
                if cell not in REQUEST_CODES:
                    raise ValueError(f"row {number}: unknown request code {cell!r}")
                requests.add(REQUEST_CODES[cell])
        rows.append({
            "csv_row": number,
            "name": rec[COL_NAME].strip(),
            "standard_name": rec[COL_STDNAME].strip(),
            "units": rec[COL_UNITS].strip(),
            "dims": rec[COL_DIMS].strip(),
            "requests": requests,
        })
    return rows


@pytest.fixture(scope="session")
def cmip7_tables():
    """{table file name: variable_entry} for the upstream CMIP7 realm tables."""
    tables = {}
    for path in sorted(TABLES_DIR.glob("CMIP7_*.json")):
        entries = load_json_strict(path).get("variable_entry")
        if entries:
            tables[path.name] = entries
    return tables


@pytest.fixture(scope="session")
def cmip7_coordinates():
    return load_json_strict(TABLES_DIR / "CMIP7_coordinate.json")["axis_entry"]


@pytest.fixture(scope="session")
def aerocom4_tables():
    """{table file name: full table dict} for tables/AEROCOM4_*.json."""
    paths = aerocom4_table_paths()
    assert paths, "no tables/AEROCOM4_*.json found"
    return {p.name: load_json_strict(p) for p in paths}


@pytest.fixture(scope="session")
def labels():
    return {
        kind: set(load_json_strict(SPLIT_VIEW / f"{kind}_label.json"))
        for kind in ("temporal", "vertical", "horizontal", "area")
    }


@pytest.fixture(scope="session")
def frequencies():
    return set(load_json_strict(SPLIT_VIEW / "frequency.json"))


@pytest.fixture(scope="session")
def mapping():
    assert MAPPING_CSV.exists(), f"{MAPPING_CSV.relative_to(REPO_ROOT)} is missing"
    with open(MAPPING_CSV, newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == MAPPING_COLUMNS, f"mapping columns must be {MAPPING_COLUMNS}"
        rows = list(reader)
    for row in rows:
        row["csv_row"] = int(row["csv_row"])
    return rows


@pytest.fixture(scope="session")
def cf_standard_names(pytestconfig):
    """Standard names (and aliases) from the current CF standard-name table.

    Downloaded once into the pytest cache; the tests using it are skipped if it
    cannot be downloaded.
    """
    cache_dir = Path(pytestconfig.cache.mkdir("cf-standard-names"))
    xml = cache_dir / "cf-standard-name-table.xml"
    if not xml.exists():
        try:
            urllib.request.urlretrieve(CF_TABLE_URL, xml)
        except OSError as err:
            pytest.skip(f"cannot download the CF standard-name table: {err}")
    text = xml.read_text()
    return set(re.findall(r'<(?:entry|alias) id="([^"]+)"', text))
