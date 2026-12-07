"""AeroCom-Phase4-variables-not-in-CMIP7.csv lists exactly the variables of the AEROCOM4 tables,
in the column layout of the CMIP7 data request variables CSV."""

import csv

import pytest

from conftest import AEROCOM4_DIR, REPO_ROOT, split_branded_key

VARIABLES_CSV = AEROCOM4_DIR / "AeroCom-Phase4-variables-not-in-CMIP7.csv"
CMIP7_CSV = REPO_ROOT / "CMIP7_data_request_v1.0beta - Variables_v1.2.2.4(3).csv"
NORESM_CSV = AEROCOM4_DIR / "NorESM-CAM-output-AeroComPhase4.csv"
DROPPED = {  # NorESM V1.0 table and CMIP6 columns, which the AeroCom table leaves out
    "NorESM3 name V1.0 table ", "CMIP6 Compound Name",
    "Link to Ranking", "Min Rank in CMIP6 download statistics", "CMIP6 Table (legacy)",
    "CMIP6 Frequency (legacy)", "Table Section (CMIP6)", "Priority 3 (CMIP6)",
    "Priority 2 (CMIP6)", "Priority 1 (CMIP6)", "Flag - variable change since CMIP6",
}


@pytest.fixture(scope="module")
def variables():
    with open(VARIABLES_CSV, newline="") as fh:
        reader = csv.DictReader(fh)
        return reader.fieldnames, list(reader)


def test_columns_follow_cmip7_variables_csv(variables):
    if not CMIP7_CSV.exists():
        pytest.skip("CMIP7 data request variables CSV not in the repository root")
    with open(CMIP7_CSV, newline="") as fh:
        reference = next(csv.reader(fh))
    assert variables[0] == [c for c in reference if c not in DROPPED]


def test_lists_every_aerocom4_table_variable(variables, aerocom4_tables):
    _, rows = variables
    listed = {r["Branded Variable Name"] for r in rows}
    defined = {k for t in aerocom4_tables.values() for k in t["variable_entry"]}
    assert listed == defined


def test_rows_match_table_entries(variables, aerocom4_tables, frequencies):
    _, rows = variables
    entries = {k: e for t in aerocom4_tables.values() for k, e in t["variable_entry"].items()}
    compound = set()
    for row in rows:
        key = row["Branded Variable Name"]
        entry = entries[key]
        out_name, temporal, *_ = split_branded_key(key)
        realm = entry["modeling_realm"].split()[0]
        assert row["CMIP7 Compound Name"] == f"{realm}.{out_name}.{key.split('_', 1)[1]}.{row['CMIP7 Freq.']}.glb"
        assert row["CMIP7 Compound Name"] not in compound
        compound.add(row["CMIP7 Compound Name"])
        assert row["CMIP7 Freq."] in frequencies
        assert row["Units (from Physical Parameter)"] == entry["units"]
        assert row["CF Standard Name (from Physical Parameter)"] == entry["standard_name"]
        assert row["Dimensions"] == ", ".join(entry["dimensions"])
        assert row["Cell Methods"] == entry["cell_methods"]
        assert row["Temporal Shape"] == ("time-point" if temporal == "tpt" else "time-intv")
        assert row["Title"] == entry["long_name"]
        assert row["Description"]
        assert row["Vertical Dimension"] == ("60" if "alevel" in entry["dimensions"] else "1")


def test_none_is_in_the_cmip7_request(variables, cmip7_tables):
    _, rows = variables
    upstream = {k for entries in cmip7_tables.values() for k in entries}
    assert not {r["Branded Variable Name"] for r in rows} & upstream


def test_noresm_names_come_from_the_noresm_mapping(variables):
    """Dependency names, else Sara's suggestions; conccn<mode> gets a per-mode NCONC name."""
    _, rows = variables
    with open(NORESM_CSV, newline="") as fh:
        records = list(csv.reader(fh))[1:]
    has_name = {r[0].strip() for r in records if r[1].strip() or r[2].strip()}
    for row in rows:
        name = row["Physical Parameter"]
        if name.startswith("conccnmode"):
            name = "conccn<mode>"
        assert bool(row["NorESM3 name (dependency)"]) == (name in has_name or row["Physical Parameter"] in has_name), name

    by_name = {r["Physical Parameter"]: r["NorESM3 name (dependency)"] for r in rows}
    assert by_name["od440aer"] == "DOD440"  # dependency name only
    assert by_name["cldhgh"] == "CLDHGH"  # suggestion only
    assert by_name["conccnmode01"] == "CCN5_1, NCONC01"  # both, suggestion per mode
    assert by_name["conccnmode14"] == "CCN5_1, NCONC14"
    assert by_name["conccn10"] == "NCONC01,...NCONC14, SIGMA01,...SIGMA14, NMR01,..NMR14"
    assert by_name["mmrbc"] == ""  # no name in the mapping
