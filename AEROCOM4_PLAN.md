# Plan: add AeroCom Phase 4 (CTRL 2026) diagnostics to the CMOR tables

## Status / handover (read first)
**Implementation complete.** The test-first acceptance suite is fully green
without weakening it: 998 tests passed. The generated output covers all 231
non-coordinate request rows with 267 mapping rows, and contains 105 local
AEROCOM4 variable entries across the three realm tables.

Already done:
- The request CSV was moved (it was untracked) to
  `tables/aerocom4/AeroCom-Phase4-outputrequest-CTRL2026.csv`. The tests read it from there.
- `tests/conftest.py` holds the shared fixtures, CSV parsing and the mapping contract.
- `tests/test_aerocom4_tables.py` checks the structure of every `tables/AEROCOM4_*.json`:
  - the header is copied from `CMIP7_<realm>.json`, with `table_id` set to `AEROCOM4_<realm>` and an empty `checksum`;
  - `axis_entry` only adds new coordinates, with the same field set as CMIP7 axes;
  - there are no duplicate JSON keys, and no clashes with CMIP7 branded keys;
  - every entry has all 10 fields, with none empty and no TODO/FIXME/`??` placeholders;
  - `out_name` is alphanumeric only (so `icnc_vert` → e.g. `icncvert`) and matches the key;
  - labels exist in the split-view CVs;
  - dimensions exist in the coordinate table, the table's own axes or `alevel`/`alevhalf`;
  - `tavg` uses `time` with `time: mean`, `tpt` uses `time1` with `time: point`, and `ti` has no time axis;
  - `hxy` entries have `cell_measures` starting `area: areacella`;
  - `al` uses `alevel`, `alh` uses `alevhalf`, and `u` has no generic level;
  - `standard_name` is in CF table v95, downloaded and cached in `.pytest_cache`, or already used by the CMIP7 tables;
  - an entry reusing a CMIP7 `out_name` keeps that variable's `standard_name` and `units`.
- `tests/test_aerocom4_mapping.py` checks `tables/aerocom4/aerocom4_mapping.csv` against the request CSV.
  - Columns: `csv_row,aerocom_name,action,table,branded_key,frequency`.
    - `csv_row` is the 1-based csv.reader record number.
    - `action` is one of `cmip7|cmip7-alias|derive|new`. CMIP7 tables are used only by the first two.
    - `frequency` is a space-separated list of CMIP frequencies: M→`mon`, D→`day`, 3H/"3H (or at least daily)"→`3hr`, 3H-INST→`3hr` on a `tpt` key.
  - Every non-coordinate CSV row is mapped to an existing entry, and the requested (frequency, instantaneous) set is covered exactly.
  - Placeholder rows expand to their variables:
    - `conccn<mode>` → `conccnmodeNN`;
    - `mmr<mode>` → `mmrmodeNN` (NN = 01,02,04,05,06,07,08,09,10,12,13,14);
    - `sconcdust` → 8 `sconc*` species. Each expanded variable carries the full request.
  - The two `icc` rows map to different variables.
  - The fixed alias table (`EXPECTED_ALIASES`) and derived table (`EXPECTED_DERIVED`) in the test file hold the B and C lists below. **`rh750hPa` → `hur_tavg-700hPa-hxy-air` alias.**
  - 440/870 nm entries use `lambda440nm`/`lambda870nm` axes defined in the AEROCOM4 table.
  - The CCN entries ccn005…ccn075 use the CMIP7 CCN `standard_name`, have units `m-3`, and have a single RH singleton axis with value 100 + supersaturation.
- `tests/test_aerocom4_generator.py`: `python scripts/build_aerocom4_tables.py --check` exits 0, meaning regenerating changes nothing and hand-filled entries are preserved.
- `tests/test_aerocom4_cmor.py` runs `scripts/cmor_test_aerocom4.py` (already written) in a subprocess for every AEROCOM4 entry. It writes dummy data with CMOR as experiment `AP4-CTRL-PD-NudTran`, source `NorESM3-LM` / institution `NCC`, then checks the file's `branded_variable`, `activity_id`, `experiment_id` and `frequency`.
  - Supported shapes: lon/lat with `time` (mon) or `time1` (3hr) or no time (`ti`); `alevel`/`alevhalf` (hybrid sigma; `ps`/`ps1` formula terms); any singleton coordinate.
  - Any other multi-valued axis (e.g. a size-bin axis) needs the writer extended.
  - Seven CMIP7 "harness" cases verify the writer itself and **already pass**.

Current state: the 7 CMOR harness cases pass. Everything else fails, errors, or is skipped (empty parametrization) because the AEROCOM4 tables, the mapping and the generator do not exist yet. Parametrized per-entry table tests appear once the tables exist.

Run (no local pytest/cmor; pixi is installed in `~/.pixi/bin`):
```
~/.pixi/bin/pixi exec --spec cmor=3.15.1 --spec python=3.13 --spec netcdf4 --spec pytest pytest tests -q
```
Every test (including the sandbox checks) was validated against sample entries `mmrbc_tpt-al-hxy-u`
and `od440aer_tavg-u-hxy-u`. Each test passed on the valid entries and failed on deliberately broken ones.

## Problem
The AeroCom request CSV (now `tables/aerocom4/AeroCom-Phase4-outputrequest-CTRL2026.csv`) lists 251 rows:
231 variables plus 20 coordinate rows (a, b, ap, az, … are CMOR formula terms, so no
action is needed for them). CMOR needs a table entry for every variable, which means
the variables missing from `tables/CMIP7_*.json` must be added following
`tables-cvs/local/README.md`, step 4. Upstream files stay untouched, and the new
entries go in `tables/AEROCOM4_<realm>.json`.
The CVs (activity `aerocom4` and the AP4-CTRL-* experiments) are already in
`tables-cvs/local/aerocom-phase-vi.json`, so no CV changes are needed.

## Decisions (confirmed with user)
- **Scope:** all CSV variable rows, including those with no analysis request.
- **440/870 nm:** new `*440*`/`*870*` entries plus new `lambda440nm` and `lambda870nm` axes. These are the AERONET wavelengths; CMIP7's 443/865 nm entries are not used for them.
- **Invalid CF standard names:** use the closest valid CF name, or a generic parent name, and put the precise meaning in `long_name` and `comment`.
- **`<mode>` placeholders:** expand for OsloAero modes 01,02,04,05,06,07,08,09,10,12,13,14, giving `conccnmodeNN` and `mmrmodeNN`.
- **`sconcdust` ("all species"):** expand to sconcbc, sconcoa, sconcso4, sconcss, sconcdust, sconcno3, sconcnh4 and sconcsoa (kg m-3, lowest model level).
- **Tables:** split by realm into `AEROCOM4_aerosol.json`, `AEROCOM4_atmos.json` and `AEROCOM4_atmosChem.json`.
- **Generator:** a script builds the skeleton (Headers, entries derived from upstream, stubs for new variables). The genuinely new entries are then completed by hand.
- **Mapping file:** a lookup from AeroCom name to table file and branded key, covering every CSV row.

## Findings from the analysis
The per-variable classification below was made by comparing each CSV row (out_name, standard_name, units, dimensions, requested sampling) with `tables/CMIP7_*.json`; re-check each pairing when building the spec.

Sampling rules:
- CMIP7 tables do not encode frequency, which is set at write time. The only thing that matters is `tavg` versus `tpt`.
- A request of `3H-INST` becomes `tpt` with `time1`. A request of M, D, 3H or "3H (or at least daily)" becomes `tavg`.
- The "All columns to right" column concatenates reviewer remarks such as "LR: Y" or "SMB: duplicate?", so requests are read from the per-analysis columns only.

### A. Already in CMIP7 with the same out_name and sampling: no new entry (129)
Examples: abs550aer, od550*, load{bc,so4,…}, emi*, dry*, wet*, rsut, rlut, cl, cli, ta, ua, ccn1, and others.
Notes:
- CSV "2D" for rld, rsd, rlu, rsu and their clear-sky variants is a CSV error; CMIP7 has them on `alh`, so use that.
- `emilnox` is "3D" in the CSV but CMIP7 has it as a column total; use CMIP7.

### B. In CMIP7 under another name: mapping only, no new entry (~20)
| AeroCom name | CMIP7 branded key to use |
|---|---|
| ccn02 | ccnp02_tavg-al-hxy-u |
| convclt | cltc_tavg-u-hxy-u |
| loaddu | loaddust_tavg-u-hxy-u |
| ua10m / va10m | uas_tavg-h10m-hxy-u / vas_tavg-h10m-hxy-u |
| tasmax / tasmin | tas_tmax-h2m-hxy-u / tas_tmin-h2m-hxy-u |
| omega | wap_tavg-al-hxy-u |
| omega500hPa | wap_tavg-500hPa-hxy-air |
| ta700 | ta_tavg-700hPa-hxy-air |
| rsutca, rsutcsca, rlutca, rlutcsca | rsutaf, rsutcsaf, rlutaf, rlutcsaf (`_tavg-u-hxy-u`) |
| mmrpm10 | sfpm10_tavg-al-hxy-u |
| aoa | aoanh_tavg-al-hxy-u (confirm, or add a generic `aoa`) |
| icnc_ct | cldnci_tavg-u-hxy-cl |

Each pairing is checked by comparing `standard_name`, `units` and `dimensions` before it is accepted.

### C. Upstream variable, but the requested sampling or level is missing: new entry reusing upstream metadata (~15)
Copy the upstream `standard_name`, `units` and `long_name`, then change the temporal label, dimensions and cell_methods.
- `tpt-al-hxy-u` (3H-INST on model levels) for mmraerh2o, mmrbc, mmrdust, mmrnh4, mmrno3, mmroa, mmrso4, mmrsoa and mmrss.
- `co_tpt-al-hxy-u` for mmrco.
- `ua_tavg-200hPa-hxy-air` and `va_tavg-200hPa-hxy-air` for ua200 and va200. Upstream has these only as `tpt`.
- `mcu_tavg-500hPa-hxy-air` for mcu500hPa.
- `hur_tavg-200hPa-hxy-air` for rh200hPa.
- rh750hPa: **not derived**. `750hPa` is not a registered vertical label, so it is mapped as an alias to `hur_tavg-700hPa-hxy-air` (see B and Open issues; encoded in the tests).

### D. Genuinely new variables, filled in by hand (~75 after expansion)
- **Optics, column:** abs440aer, abs870aer, od440aer, od870aer, abs550dryaer, od550dryaer.
- **Optics, 3D:** ac550aer, ac550bc, ac550dryaer, ec550bc, ec550dryaer, ec550dust, ec550no3, ec550oa, ec550so4, ec550ss.
- **Optics, surface:** ac550rh40aer, ac550rh85aer, ec550rh40aer, ec550rh85aer. These need RH reference axes such as `hur40pct` and `hur85pct`.
- **CCN:** ccn005, ccn008, ccn012, ccn03, ccn045, ccn06 and ccn075. Each copies the `ccnp02` metadata and gets a new supersaturation axis, e.g. `hur100p05pct`, modelled on `hur100p2pct`.
- **Aerosol number:** aernuclrate (tpt), and conccn3, conccn10, conccn60, conccn100 and conccn500 (tpt). These may need diameter-threshold axes.
- **Mode expansion:** `conccnmodeNN` and `mmrmodeNN` for the 12 OsloAero modes. The CSV gives units "m" for `mmr<mode>`; this will be corrected to kg kg-1.
- **Loads and chemistry:** loaddms, loadhno3, loadmsa, loadnh3, loadso2, loadlt1du, loadlt25du, loadlt10du, loadlt1ss, loadlt25ss, chepmsa and emimtp.
- **Gas phase:** nh3, mtp, mmrco50 (CO tracer with a 50-day lifetime).
- **Clouds:** cldhgh, cldlow and cldmed (CF `high/medium/low_type_cloud_area_fraction`), the two `icc` rows (ice and liquid satellite-simulated cloud fraction, which have duplicate names in the CSV and will be renamed, e.g. `iccice` and `iccliq`), icnc_vert, reffclitop and shiptrack_nd.
- **State:** rho (air density) and dh (layer thickness).
- **Surface concentrations:** sconcbc, sconcoa, sconcso4, sconcss, sconcdust, sconcno3, sconcnh4 and sconcsoa.

## Implementation approach (for the implementing agent)
1. **Curated spec:** `tables/aerocom4/aerocom4_variables.csv` (format is up to you) lists each CSV row.
   - Each row has a `csv_row`, an action (`cmip7 | cmip7-alias | derive | new`), the realm and the branded key(s).
   - `derive` rows also name their upstream source key.
   - `new` rows have columns for the metadata, filled by hand.
   - There is **no `skip`**: scope is all rows, and the tests require every non-coordinate row to be mapped.
2. **Generator** `scripts/build_aerocom4_tables.py`. It uses plain Python and is run from the repo root.
   - It copies `Header` from `CMIP7_<realm>.json` (`table_id` `AEROCOM4_<realm>`, `checksum` "", `table_date` may differ).
   - It writes `derive` entries from upstream:
     - `tavg` uses `time` and `area: time: mean`;
     - `tpt` uses `time1` and `area: mean time: point`;
     - `cell_measures` is set to `area: areacella`.
   - It writes `new` entries from the spec.
   - It adds `axis_entry` items as copies of the closest `CMIP7_coordinate.json` entry, with the same field set:
     - lambda440nm, lambda870nm;
     - `hur100p05pct` … `hur100p75pct`;
     - RH40/RH85 axes, if used.
   - It writes `tables/aerocom4/aerocom4_mapping.csv` in **the exact column format of the tests** (see the handover section).
   - **`--check`** exits non-zero if regeneration would change any output file. A normal run must preserve hand-filled values, so `--check` passes on the finished repo.
   - It writes JSON with `indent=4` and sorted keys, matching the upstream style.
3. **Hand-fill the new entries** (D):
   - Use CF names under the "closest valid name" rule, and record the AeroCom intent in `long_name`/`comment`.
   - Fix CSV errors: `mmr<mode>` units become kg kg-1; the rh40/85 and `sconc*` rows use the `u` label with the lowest level (or `h2m`, matching CMIP7 `mmr*_tavg-h2m`). Record the choice in the README.
   - If a size-threshold or bin axis is needed, make it a singleton or extend `scripts/cmor_test_aerocom4.py`.
4. **Validation:** run `pytest tests` (command in the handover section); all tests must pass.
   - `scripts/apply_local_cvs.py` is run by the CMOR test fixture.
   - The CF table is downloaded on first run; tests using it are skipped offline, so make sure one run happens online.
5. **Docs:** add `tables/aerocom4/README.md` covering how to regenerate, the mapping format, how to run the tests, the CSV corrections and the open issues. Add a line in `tables-cvs/local/README.md` pointing to AEROCOM4 as a worked example.

## Todos
Done:
1. spec-csv: curated all 231 variable rows in `tables/aerocom4/aerocom4_variables.csv`.
2. generator: implemented `scripts/build_aerocom4_tables.py`, including
   `--check` and preservation of hand-filled values (`--force` replaces them).
3. axes: added wavelength, CCN, RH and particle-diameter axes.
4. derived-entries: generated all CMIP7 sampling/level variants.
5. new-entries: added 105 local entries across the three realm tables.
6. mapping: generated 267 lookup rows in `aerocom4_mapping.csv`.
7. green-tests: 998 passed; every AEROCOM4 entry was written with CMOR.
8. docs: added `tables/aerocom4/README.md` and linked it from the local-CVs
   workflow.

Dependencies:
- generator needs spec-csv.
- derived-entries needs generator.
- new-entries needs generator and axes.
- mapping needs generator.
- green-tests needs derived-entries, new-entries and mapping.
- docs needs green-tests.

## Open issues and notes
- **`rh750hPa`:** `750hPa` is not a registered vertical label, so a branded name with it cannot be valid. Options are: use `hur_tavg-al-hxy-u` and let users interpolate, use the 700hPa entry, or register the label upstream. The default is to map it to `hur_tavg-700hPa-hxy-air` and flag it to AeroCom.
- **Surface-only `2Dsurface` entries (rh40/85, sconc*):** these use the `u` label when the field is the lowest model level, or `h2m` if a near-surface height is meant, matching CMIP7's `mmr*_tavg-h2m`. This will be decided while filling them in.
- **CSV mistakes:** some CSV entries will be corrected in the tables and recorded in the mapping or README:
  - misspelled standard names (`atomsphere_colunm…`);
  - wrong units (`mmr<mode>` in "m"; "ms-1");
  - wrong labels (the `ua200` note says "Meridional").
- **Existing overlay name:** the overlay `aerocom-phase-vi.json` does not follow the `<activity>-additions.json` naming. It is left untouched because renaming is out of scope.
- **After a Data Request release:** re-run the generator's duplicate check, since new upstream entries may supersede the AEROCOM4 ones.
