# AeroCom Phase 4 CMOR tables

The files in this directory turn
`AeroCom-Phase4-outputrequest-CTRL2026.csv` into local CMIP7-style CMOR
tables without modifying upstream `CMIP7_*.json` files.

## Files

- `AeroCom-Phase4-outputrequest-CTRL2026.csv`: original AeroCom output
  request (moved here to give the build a stable input path).
- `NorESM-CAM-output-AeroComPhase4.csv`: mapping of AeroCom variables to
  NorESM3 (CAM) output names, an input of the generator.
- `aerocom4_variables.csv`: curated classification of every variable row as
  an unchanged CMIP7 entry, a CMIP7 alias, an entry derived from CMIP7, or a
  new AEROCOM4 entry.
- `aerocom4_mapping.csv`: AeroCom name to CMOR table and branded variable
  lookup. `csv_row` is the 1-based `csv.reader` record number. Frequencies
  use CMIP7 frequency IDs.
- `AeroCom-Phase4-variables-not-in-CMIP7.csv`: the AeroCom variables that are
  not in the CMIP7 data request, in the column layout of the CMIP7 data
  request variables CSV (the CMIP6 and `NorESM3 name V1.0 table` columns are
  left out). `NorESM3 name (dependency)` is filled from
  `NorESM-CAM-output-AeroComPhase4.csv` by AeroCom name: the file's dependency
  name, then its `Sara suggestions` (both, if different; `conccn<mode>` gets
  its own `NCONCNN` per mode). One row
  per variable and requested frequency; `CMIP7 Variable Groups` lists the
  AeroCom analyses requesting it (`aerocom4_unrequested` if none does, in
  which case monthly is assumed). Titles and descriptions are written by hand
  in `scripts/build_aerocom4_tables.py` (`TEXT`), and the CSV is regenerated
  with the tables. `UID` and `List of Experiments` are empty, as the request
  does not define them.
- `../AEROCOM4_aerosol.json`, `../AEROCOM4_atmos.json` and
  `../AEROCOM4_atmosChem.json`: generated CMOR tables.

Coordinate-only rows are not mapped. The existing formula terms are provided
by `CMIP7_formula_terms.json`.

## Regenerate

Run from the repository root:

```bash
python scripts/build_aerocom4_tables.py
python scripts/build_aerocom4_tables.py --check
```

The generator preserves the request's row order in the generated mapping,
copies variable metadata from upstream where possible, preserves existing
hand-filled AEROCOM4 axes and entries, and refuses a non-current repository
state with `--check`. Use `--force` only when intentionally replacing those
hand edits. Re-run it after merging a CMIP7 Data Request update and review
any new upstream name clashes.

## Test

```bash
python scripts/apply_local_cvs.py
~/.pixi/bin/pixi exec --spec cmor=3.15.1 --spec python=3.13 \
    --spec netcdf4 --spec pytest pytest tests
```

The tests verify mapping completeness, CF standard names, branded labels,
dimensions, generator reproducibility, and CMOR writing for every AEROCOM4
entry. The CF standard-name table is downloaded into pytest's cache on the
first run.

## Deliberate interpretations

- CMIP7 does not store output frequency in its variable tables. A spreadsheet
  request for `M`, `D` or `3H` maps to `tavg`; `3H-INST` maps to `tpt`.
- AeroCom 440 and 870 nm fields use `lambda440nm` and `lambda870nm`, not
  CMIP7's 443 and 865 nm fields.
- `rh750hPa` maps to the existing 700 hPa relative-humidity variable because
  `750hPa` is not a registered vertical label.
- `<mode>` expands to OsloAero modes 01, 02, 04, 05, 06, 07, 08, 09, 10, 12,
  13 and 14. The erroneous `mmr<mode>` unit `m` is corrected to `kg kg-1`.
- The `sconcdust` "all species" request expands to BC, OA, SO4, sea salt,
  dust, nitrate, ammonium and SOA near-surface concentrations.
- The two `icc` rows become `iccice` and `iccliq`.
- Where CF has no precise standard name for a model-specific Aerosol Phase 4
  quantity, the closest valid parent name is used and the exact intent is kept
  in `long_name` and `comment`.
