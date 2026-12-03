"""CMOR can write every entry of tables/AEROCOM4_*.json (via scripts/cmor_test_aerocom4.py).

Each variable is written in its own process, as CMOR may exit the process on errors.
A few upstream CMIP7 entries with the same shapes are included to check the harness itself.
"""

import subprocess
import sys

import pytest

from conftest import REPO_ROOT, aerocom4_table_paths, load_json_strict

pytest.importorskip("cmor")
pytest.importorskip("netCDF4")

WRITER = REPO_ROOT / "scripts" / "cmor_test_aerocom4.py"

HARNESS_CASES = [
    ("CMIP7_aerosol.json", "od550aer_tavg-u-hxy-u"),     # wavelength singleton
    ("CMIP7_aerosol.json", "mmrbc_tavg-al-hxy-u"),       # model levels
    ("CMIP7_aerosol.json", "ec550aer_tpt-al-hxy-u"),     # time1 + model levels + wavelength
    ("CMIP7_aerosol.json", "ccnp02_tavg-al-hxy-u"),      # RH singleton
    ("CMIP7_atmos.json", "rld_tavg-alh-hxy-u"),          # half levels
    ("CMIP7_atmos.json", "wap_tavg-500hPa-hxy-air"),     # pressure-level singleton
    ("CMIP7_atmos.json", "tas_tmax-h2m-hxy-u"),          # height singleton, tmax
]


def _aerocom4_cases():
    return [
        (path.name, key)
        for path in aerocom4_table_paths()
        for key in load_json_strict(path).get("variable_entry", {})
    ]


@pytest.fixture(scope="module", autouse=True)
def merged_cvs():
    subprocess.run([sys.executable, "scripts/apply_local_cvs.py"], cwd=REPO_ROOT, check=True)


def _write(tmp_path, table, key):
    result = subprocess.run(
        [sys.executable, str(WRITER), str(tmp_path), "--table", table, "--variable", key],
        cwd=REPO_ROOT, capture_output=True, text=True,
    )
    log = tmp_path / "cmor.log"
    details = result.stdout + result.stderr + (log.read_text() if log.exists() else "")
    assert result.returncode == 0, details
    assert "Error" not in (log.read_text() if log.exists() else ""), details


@pytest.mark.parametrize("table,key", HARNESS_CASES, ids=[k for _, k in HARNESS_CASES])
def test_harness_writes_cmip7_entries(tmp_path, table, key):
    _write(tmp_path, table, key)


@pytest.mark.parametrize("table,key", _aerocom4_cases(), ids=lambda v: v)
def test_cmor_writes_aerocom4_entry(tmp_path, table, key):
    _write(tmp_path, table, key)
