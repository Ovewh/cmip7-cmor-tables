"""Every AeroCom Phase 4 request is covered by a CMOR table entry (tables/aerocom4/aerocom4_mapping.csv).

The mapping has one row per (CSV record, branded variable). Columns:

- csv_row: 1-based record number in AeroCom-Phase4-outputrequest-CTRL2026.csv (csv.reader numbering)
- aerocom_name: the name in the CSV (placeholders such as ``conccn<mode>`` kept as is)
- action: cmip7 (same out_name upstream) | cmip7-alias (upstream, other name)
          | derive (AEROCOM4 entry reusing upstream metadata) | new (AEROCOM4-only)
- table: table file name in tables/, e.g. CMIP7_aerosol.json or AEROCOM4_aerosol.json
- branded_key: key in that table's variable_entry
- frequency: space-separated CMIP frequencies requested for this key (e.g. "3hr mon"), "" if none
"""

import collections

import pytest

from conftest import (
    MAPPING_ACTIONS,
    TABLES_DIR,
    load_json_strict,
    request_rows,
    split_branded_key,
)

OSLO_MODES = ["01", "02", "04", "05", "06", "07", "08", "09", "10", "12", "13", "14"]
SCONC_SPECIES = ["sconcbc", "sconcoa", "sconcso4", "sconcss", "sconcdust", "sconcno3", "sconcnh4", "sconcsoa"]

# Placeholder CSV rows that expand to several out_names.
EXPANSIONS = {
    "conccn<mode>": {f"conccnmode{m}" for m in OSLO_MODES},
    "mmr<mode>": {f"mmrmode{m}" for m in OSLO_MODES},
    "sconcdust": set(SCONC_SPECIES),
}

# Confirmed in the plan: AeroCom names served by an existing CMIP7 variable of another name.
EXPECTED_ALIASES = {
    "ccn02": "ccnp02_tavg-al-hxy-u",
    "convclt": "cltc_tavg-u-hxy-u",
    "loaddu": "loaddust_tavg-u-hxy-u",
    "ua10m": "uas_tavg-h10m-hxy-u",
    "va10m": "vas_tavg-h10m-hxy-u",
    "tasmax": "tas_tmax-h2m-hxy-u",
    "tasmin": "tas_tmin-h2m-hxy-u",
    "omega": "wap_tavg-al-hxy-u",
    "omega500hPa": "wap_tavg-500hPa-hxy-air",
    "ta700": "ta_tavg-700hPa-hxy-air",
    "rsutca": "rsutaf_tavg-u-hxy-u",
    "rsutcsca": "rsutcsaf_tavg-u-hxy-u",
    "rlutca": "rlutaf_tavg-u-hxy-u",
    "rlutcsca": "rlutcsaf_tavg-u-hxy-u",
    "mmrpm10": "sfpm10_tavg-al-hxy-u",
    "icnc_ct": "cldnci_tavg-u-hxy-cl",
    "rh750hPa": "hur_tavg-700hPa-hxy-air",  # 750hPa is not a registered vertical label
}

# Confirmed in the plan: upstream variables needing a new sampling/level (AEROCOM4 "derive" entries).
EXPECTED_DERIVED = {
    **{f"mmr{s}": f"mmr{s}_tpt-al-hxy-u"
       for s in ("aerh2o", "bc", "dust", "nh4", "no3", "oa", "so4", "soa", "ss")},
    "mmrco": "co_tpt-al-hxy-u",
    "ua200": "ua_tavg-200hPa-hxy-air",
    "va200": "va_tavg-200hPa-hxy-air",
    "mcu500hPa": "mcu_tavg-500hPa-hxy-air",
    "rh200hPa": "hur_tavg-200hPa-hxy-air",
}

WAVELENGTH_ENTRIES = {
    "od440aer": "lambda440nm", "abs440aer": "lambda440nm",
    "od870aer": "lambda870nm", "abs870aer": "lambda870nm",
}

# Supersaturation (percent) of the new CCN variables; the RH axis value is 100 + this.
CCN_SUPERSATURATION = {
    "ccn005": 0.05, "ccn008": 0.08, "ccn012": 0.12, "ccn03": 0.3,
    "ccn045": 0.45, "ccn06": 0.6, "ccn075": 0.75,
}
CCN_STANDARD_NAME = "number_concentration_of_cloud_condensation_nuclei_assuming_reference_relative_humidity"

REQUEST_ROWS = request_rows()


@pytest.fixture(scope="module")
def tables():
    cache = {}

    def get(name):
        if name not in cache:
            path = TABLES_DIR / name
            cache[name] = load_json_strict(path) if path.exists() else None
        return cache[name]

    return get


@pytest.fixture(scope="module")
def by_row(mapping):
    rows = collections.defaultdict(list)
    for row in mapping:
        rows[row["csv_row"]].append(row)
    return rows


@pytest.fixture(scope="module")
def by_name(mapping):
    rows = collections.defaultdict(list)
    for row in mapping:
        rows[row["aerocom_name"]].append(row)
    return rows


def entry_for(tables, row):
    table = tables(row["table"])
    assert table is not None, f"table {row['table']} does not exist"
    entry = table.get("variable_entry", {}).get(row["branded_key"])
    assert entry is not None, f"{row['branded_key']} not in {row['table']}"
    return table, entry


def test_mapping_rows_are_well_formed(mapping, frequencies):
    seen = set()
    for row in mapping:
        ident = (row["csv_row"], row["table"], row["branded_key"])
        assert ident not in seen, f"duplicate mapping row {ident}"
        seen.add(ident)
        assert row["action"] in MAPPING_ACTIONS, row
        upstream_table = row["table"].startswith("CMIP7_")
        assert upstream_table == (row["action"] in ("cmip7", "cmip7-alias")), row
        assert row["table"].startswith(("CMIP7_", "AEROCOM4_")), row
        unknown = set(row["frequency"].split()) - frequencies
        assert not unknown, f"{row}: unknown frequencies {unknown}"


def test_mapping_refers_to_csv_variable_rows(mapping):
    known = {(r["csv_row"], r["name"]) for r in REQUEST_ROWS}
    stray = [(m["csv_row"], m["aerocom_name"]) for m in mapping
             if (m["csv_row"], m["aerocom_name"]) not in known]
    assert not stray, f"mapping rows not matching a CSV variable record: {stray}"


@pytest.mark.parametrize("req", REQUEST_ROWS, ids=lambda r: f"row{r['csv_row']}-{r['name']}")
def test_every_csv_row_is_mapped_to_an_existing_entry(by_row, tables, req):
    rows = by_row.get(req["csv_row"])
    assert rows, "not in the mapping"
    for row in rows:
        _, entry = entry_for(tables, row)
        if row["action"] == "cmip7":
            assert entry["out_name"] == req["name"]


@pytest.mark.parametrize(
    "req", [r for r in REQUEST_ROWS if r["requests"]], ids=lambda r: f"row{r['csv_row']}-{r['name']}"
)
def test_requested_sampling_is_covered(by_row, req):
    """3H-INST needs a tpt entry; M/D/3H need a time-aggregated entry; frequencies are recorded."""
    rows = by_row.get(req["csv_row"], [])
    got = set()
    for row in rows:
        inst = split_branded_key(row["branded_key"])[1] == "tpt"
        got |= {(f, inst) for f in row["frequency"].split()}
    if req["name"] in EXPANSIONS:
        # each expanded variable must carry the full request
        for out_name in EXPANSIONS[req["name"]]:
            mine = [r for r in rows if split_branded_key(r["branded_key"])[0] == out_name]
            sub = {(f, split_branded_key(r["branded_key"])[1] == "tpt")
                   for r in mine for f in r["frequency"].split()}
            assert sub == req["requests"], out_name
    assert got == req["requests"]


@pytest.mark.parametrize("placeholder", sorted(EXPANSIONS))
def test_placeholder_rows_are_expanded(by_name, placeholder):
    rows = by_name.get(placeholder, [])
    out_names = {split_branded_key(r["branded_key"])[0] for r in rows}
    assert out_names == EXPANSIONS[placeholder]
    assert all(r["action"] == "new" and r["table"].startswith("AEROCOM4_") for r in rows)


def test_duplicate_csv_names_map_to_distinct_variables(by_name):
    for name, rows in by_name.items():
        csv_rows = {r["csv_row"] for r in rows}
        if len(csv_rows) > 1:
            keys = [{r["branded_key"] for r in rows if r["csv_row"] == n} for n in csv_rows]
            assert not set.intersection(*keys), f"{name}: rows {sorted(csv_rows)} share a variable"


@pytest.mark.parametrize("name,key", sorted(EXPECTED_ALIASES.items()))
def test_cmip7_aliases(by_name, name, key):
    rows = by_name.get(name, [])
    assert [(r["action"], r["branded_key"]) for r in rows] == [("cmip7-alias", key)]
    assert rows[0]["table"].startswith("CMIP7_")


@pytest.mark.parametrize("name,key", sorted(EXPECTED_DERIVED.items()))
def test_derived_entries(by_name, tables, cmip7_tables, name, key):
    rows = [r for r in by_name.get(name, []) if r["branded_key"] == key]
    assert len(rows) == 1, f"{name} is not mapped to {key}"
    assert rows[0]["action"] == "derive"
    _, entry = entry_for(tables, rows[0])
    upstream = [e for entries in cmip7_tables.values() for e in entries.values()
                if e["out_name"] == entry["out_name"]]
    assert upstream, f"no CMIP7 variable with out_name {entry['out_name']}"


@pytest.mark.parametrize("name,axis", sorted(WAVELENGTH_ENTRIES.items()))
def test_wavelength_entries(by_name, tables, name, axis):
    rows = by_name.get(name, [])
    assert rows and all(r["action"] == "new" for r in rows)
    for row in rows:
        table, entry = entry_for(tables, row)
        assert entry["out_name"] == name
        assert axis in entry["dimensions"]
        definition = table.get("axis_entry", {}).get(axis)
        assert definition, f"{axis} not defined in {row['table']} axis_entry"
        assert definition["standard_name"] == "radiation_wavelength"
        assert definition["units"] == "nm"
        assert float(definition["value"]) == float(axis[len("lambda"):-len("nm")])


@pytest.mark.parametrize("name,ss", sorted(CCN_SUPERSATURATION.items()))
def test_ccn_entries(by_name, tables, cmip7_coordinates, name, ss):
    rows = by_name.get(name, [])
    assert rows
    for row in rows:
        table, entry = entry_for(tables, row)
        assert entry["out_name"] == name
        assert entry["standard_name"] == CCN_STANDARD_NAME
        assert entry["units"] == "m-3"
        axes = {**cmip7_coordinates, **table.get("axis_entry", {})}
        rh = [axes[d] for d in entry["dimensions"]
              if axes.get(d, {}).get("standard_name") == "relative_humidity"]
        assert len(rh) == 1, "needs exactly one relative_humidity singleton axis"
        assert float(rh[0]["value"]) == pytest.approx(100.0 + ss)
