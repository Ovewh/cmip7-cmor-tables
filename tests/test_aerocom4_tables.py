"""Structural checks of tables/AEROCOM4_<realm>.json (rules from tables-cvs/local/README.md, step 4)."""

import re

import pytest

from conftest import (
    AEROCOM4_REALMS,
    TABLES_DIR,
    aerocom4_table_paths,
    load_json_strict,
    split_branded_key,
)

REQUIRED_FIELDS = (
    "cell_measures", "cell_methods", "comment", "dimensions", "long_name",
    "modeling_realm", "out_name", "positive", "standard_name", "units",
)
# Header fields that may differ from the CMIP7_<realm>.json header.
HEADER_OWN_FIELDS = {"table_id", "checksum", "table_date"}
GENERIC_LEVELS = {"alevel", "alevhalf"}
PLACEHOLDER = re.compile(r"TODO|FIXME|XXX|\?\?", re.IGNORECASE)


def _entries():
    params = []
    for path in aerocom4_table_paths():
        for key in load_json_strict(path).get("variable_entry", {}):
            params.append(pytest.param(path.name, key, id=f"{path.stem}:{key}"))
    return params


ENTRIES = _entries()


def test_aerocom4_tables_exist():
    names = {p.name for p in aerocom4_table_paths()}
    assert names, "no tables/AEROCOM4_*.json"
    allowed = {f"AEROCOM4_{realm}.json" for realm in AEROCOM4_REALMS}
    assert names <= allowed, f"unexpected tables: {sorted(names - allowed)}"


@pytest.mark.parametrize("table", [p.name for p in aerocom4_table_paths()])
def test_header_copied_from_cmip7(aerocom4_tables, table):
    realm = table.removeprefix("AEROCOM4_").removesuffix(".json")
    header = aerocom4_tables[table]["Header"]
    upstream = load_json_strict(TABLES_DIR / f"CMIP7_{realm}.json")["Header"]
    assert header["table_id"] == f"AEROCOM4_{realm}"
    assert header["checksum"] == ""
    assert set(header) == set(upstream)
    differing = {k for k in upstream if k not in HEADER_OWN_FIELDS and header[k] != upstream[k]}
    assert not differing, f"header fields differ from CMIP7_{realm}.json: {sorted(differing)}"


@pytest.mark.parametrize("table", [p.name for p in aerocom4_table_paths()])
def test_axis_entries_only_add_new_coordinates(aerocom4_tables, cmip7_coordinates, table):
    axes = aerocom4_tables[table].get("axis_entry", {})
    redefined = set(axes) & set(cmip7_coordinates)
    assert not redefined, f"axes already in CMIP7_coordinate.json: {sorted(redefined)}"
    template_fields = set(cmip7_coordinates["lambda550nm"])
    for name, axis in axes.items():
        assert set(axis) == template_fields, f"{name}: fields differ from CMIP7 axis entries"
        assert axis["standard_name"] and axis["units"] and axis["out_name"], name


@pytest.mark.parametrize("table", [p.name for p in aerocom4_table_paths()])
def test_axis_standard_names_are_valid_cf(aerocom4_tables, cf_standard_names, table):
    for name, axis in aerocom4_tables[table].get("axis_entry", {}).items():
        assert axis["standard_name"] in cf_standard_names, f"{name}: {axis['standard_name']}"


def test_no_branded_key_clashes_with_cmip7(aerocom4_tables, cmip7_tables):
    upstream = {k for entries in cmip7_tables.values() for k in entries}
    ours = [k for t in aerocom4_tables.values() for k in t.get("variable_entry", {})]
    assert len(ours) == len(set(ours)), "same branded key in several AEROCOM4 tables"
    clash = sorted(set(ours) & upstream)
    assert not clash, f"already defined in the CMIP7 tables (use those): {clash}"


@pytest.mark.parametrize("table,key", ENTRIES)
def test_entry_fields(aerocom4_tables, table, key):
    entry = aerocom4_tables[table]["variable_entry"][key]
    assert set(entry) == set(REQUIRED_FIELDS)
    for field in ("standard_name", "units", "long_name", "modeling_realm", "out_name", "cell_methods"):
        assert entry[field], f"empty {field}"
    for field, value in entry.items():
        text = " ".join(value) if isinstance(value, list) else str(value)
        assert not PLACEHOLDER.search(text), f"placeholder left in {field}: {value!r}"
    assert entry["positive"] in ("", "up", "down")
    realm = table.removeprefix("AEROCOM4_").removesuffix(".json")
    assert realm in entry["modeling_realm"].split()


@pytest.mark.parametrize("table,key", ENTRIES)
def test_branded_key(aerocom4_tables, labels, table, key):
    entry = aerocom4_tables[table]["variable_entry"][key]
    out_name, temporal, vertical, horizontal, area = split_branded_key(key)
    assert re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", out_name), "out_name: letters and digits only"
    assert entry["out_name"] == out_name
    assert temporal in labels["temporal"]
    assert vertical in labels["vertical"]
    assert horizontal in labels["horizontal"]
    assert area in labels["area"]


@pytest.mark.parametrize("table,key", ENTRIES)
def test_dimensions_and_sampling(aerocom4_tables, cmip7_coordinates, table, key):
    tab = aerocom4_tables[table]
    entry = tab["variable_entry"][key]
    dims = entry["dimensions"]
    assert isinstance(dims, list) and len(dims) == len(set(dims))
    known = set(cmip7_coordinates) | set(tab.get("axis_entry", {})) | GENERIC_LEVELS
    unknown = [d for d in dims if d not in known]
    assert not unknown, f"unknown dimensions {unknown}"

    _, temporal, vertical, horizontal, _ = split_branded_key(key)
    methods = entry["cell_methods"]
    if temporal == "tavg":
        assert "time" in dims and "time1" not in dims
        assert "time: mean" in methods
    elif temporal == "tpt":
        assert "time1" in dims and "time" not in dims
        assert "time: point" in methods
    elif temporal == "ti":
        assert not {"time", "time1"} & set(dims)

    if horizontal == "hxy":
        assert "longitude" in dims and "latitude" in dims
        assert entry["cell_measures"].startswith("area: areacella")
    if vertical == "al":
        assert "alevel" in dims
    elif vertical == "alh":
        assert "alevhalf" in dims
    elif vertical == "u":
        assert not GENERIC_LEVELS & set(dims)


@pytest.mark.parametrize("table,key", ENTRIES)
def test_standard_name_is_valid_cf(aerocom4_tables, cmip7_tables, cf_standard_names, table, key):
    name = aerocom4_tables[table]["variable_entry"][key]["standard_name"]
    used_upstream = {e["standard_name"] for entries in cmip7_tables.values() for e in entries.values()}
    assert name in cf_standard_names or name in used_upstream, f"not a CF standard name: {name}"


@pytest.mark.parametrize("table,key", ENTRIES)
def test_upstream_out_name_keeps_upstream_metadata(aerocom4_tables, cmip7_tables, table, key):
    """An entry reusing a CMIP7 out_name (e.g. mmrbc at tpt) must keep its standard_name and units."""
    entry = aerocom4_tables[table]["variable_entry"][key]
    upstream = [e for entries in cmip7_tables.values() for e in entries.values()
                if e["out_name"] == entry["out_name"]]
    if not upstream:
        pytest.skip("out_name not used upstream")
    assert any(
        e["standard_name"] == entry["standard_name"] and e["units"] == entry["units"]
        for e in upstream
    ), "standard_name/units differ from every CMIP7 entry with this out_name"
