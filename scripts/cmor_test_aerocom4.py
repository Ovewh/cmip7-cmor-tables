"""
Write one variable from a table with CMOR, using dummy data, to check that the
table entry is usable (dimensions, coordinates, CVs, units).

Handles the shapes used by the AeroCom Phase 4 tables: (longitude, latitude) plus
optionally `time` (tavg, written as monthly) or `time1` (tpt, written as 3-hourly),
`alevel` / `alevhalf` (standard hybrid sigma, with p0/a/b/ps formula terms) and
any singleton coordinates (wavelength, pressure level, height, ...), which CMOR
adds itself. Fixed fields (`ti`) are written without a time axis.

Uses the merged CVs from `scripts/apply_local_cvs.py`, so run that first.

Example (from the repository root):

    python scripts/cmor_test_aerocom4.py <output-dir> \\
        --table AEROCOM4_aerosol.json --variable od440aer_tavg-u-hxy-u

Exits non-zero if CMOR fails or the file lacks the expected attributes.
tests/test_aerocom4_cmor.py runs this for every entry in tables/AEROCOM4_*.json.
"""

import argparse
import json
import os
import sys

import cmor
import netCDF4
import numpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cmor_test_local import CVS_FILE, DATASET_INFO  # noqa: E402

NLAT, NLON = 3, 4
LEV = numpy.array([0.85, 0.55, 0.25])
LEV_BOUNDS = numpy.array([1.0, 0.7, 0.4, 0.1])
LEV_HALF = LEV_BOUNDS
P0 = 100000.0
# temporal label -> (frequency, time axis values, time bounds or None)
SAMPLING = {
    "tavg": ("mon", [15.0, 45.0], [0.0, 30.0, 60.0]),
    "tmax": ("mon", [15.0, 45.0], [0.0, 30.0, 60.0]),
    "tmin": ("mon", [15.0, 45.0], [0.0, 30.0, 60.0]),
    "tpt": ("3hr", [0.125, 0.25], None),
    "ti": ("fx", None, None),
}


def axis_definitions(table_file):
    """Coordinates known to CMOR for this table: CMIP7_coordinate.json plus the table's own."""
    with open(os.path.join("tables", "CMIP7_coordinate.json")) as fh:
        axes = json.load(fh)["axis_entry"]
    with open(os.path.join("tables", table_file)) as fh:
        table = json.load(fh)
    axes.update(table.get("axis_entry", {}))
    return table, axes


def make_axes(dims, axes_def, temporal):
    """Create the CMOR axes; return (axis ids in data order, shape, hybrid level info)."""
    _, times, time_bounds = SAMPLING[temporal]
    time_id = level = None
    lat = cmor.axis("latitude", units="degrees_north",
                    coord_vals=numpy.array([10.0, 20.0, 30.0]),
                    cell_bounds=numpy.array([5.0, 15.0, 25.0, 35.0]))
    lon = cmor.axis("longitude", units="degrees_east",
                    coord_vals=numpy.array([0.0, 90.0, 180.0, 270.0]),
                    cell_bounds=numpy.array([-45.0, 45.0, 135.0, 225.0, 315.0]))
    for dim in dims:
        if dim in ("time", "time1"):
            kwargs = {"cell_bounds": numpy.array(time_bounds)} if time_bounds else {}
            time_id = cmor.axis(dim, units="days since 2000-01-01",
                                coord_vals=numpy.array(times), **kwargs)
        elif dim == "alevel":
            level = ("full", cmor.axis("standard_hybrid_sigma", units="1",
                                       coord_vals=LEV, cell_bounds=LEV_BOUNDS))
        elif dim == "alevhalf":
            level = ("half", cmor.axis("standard_hybrid_sigma_half", units="1",
                                       coord_vals=LEV_HALF))
        elif dim in ("latitude", "longitude"):
            continue
        elif axes_def.get(dim, {}).get("value", "") == "":
            sys.exit(f"dimension '{dim}' is not a singleton; extend {os.path.basename(__file__)}")
        # singleton coordinates (wavelength, plev, height, ...) are added by CMOR

    ids, shape = [], []
    if time_id is not None:
        ids.append(time_id)
        shape.append(len(times))
    if level is not None:
        ids.append(level[1])
        shape.append(len(LEV) if level[0] == "full" else len(LEV_HALF))
    ids += [lat, lon]
    shape += [NLAT, NLON]

    ps = None
    if level is not None:
        kind, lev = level
        cmor.zfactor(zaxis_id=lev, zfactor_name="p0", units="Pa", zfactor_values=P0)
        if kind == "full":
            cmor.zfactor(zaxis_id=lev, zfactor_name="a", axis_ids=[lev],
                         zfactor_values=numpy.zeros(len(LEV)), zfactor_bounds=numpy.zeros(len(LEV_BOUNDS)))
            cmor.zfactor(zaxis_id=lev, zfactor_name="b", axis_ids=[lev],
                         zfactor_values=LEV, zfactor_bounds=LEV_BOUNDS)
        else:
            cmor.zfactor(zaxis_id=lev, zfactor_name="a_half", axis_ids=[lev],
                         zfactor_values=numpy.zeros(len(LEV_HALF)))
            cmor.zfactor(zaxis_id=lev, zfactor_name="b_half", axis_ids=[lev], zfactor_values=LEV_HALF)
        ps_axes = [a for a in ids if a != lev]
        # surface pressure on time points (time1) is the formula term "ps1"
        ps_name = "ps1" if "time1" in dims else "ps"
        ps = (cmor.zfactor(zaxis_id=lev, zfactor_name=ps_name, axis_ids=ps_axes, units="Pa"),
              [s for a, s in zip(ids, shape) if a != lev])
    return ids, shape, ps


def main():
    parser = argparse.ArgumentParser(
        description=__doc__.strip().split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("outdir")
    parser.add_argument("--table", required=True, help="table file name in tables/")
    parser.add_argument("--variable", required=True, help="branded variable name")
    parser.add_argument("--experiment", default="AP4-CTRL-PD-NudTran")
    parser.add_argument("--activity", default="aerocom4")
    parser.add_argument("--source-id", default="NorESM3-LM")
    parser.add_argument("--institution-id", default="NCC")
    args = parser.parse_args()

    table, axes_def = axis_definitions(args.table)
    entry = table["variable_entry"].get(args.variable)
    if entry is None:
        sys.exit(f"{args.variable} not in {args.table}")
    temporal = args.variable.split("_", 1)[1].split("-")[0]
    if temporal not in SAMPLING:
        sys.exit(f"temporal label '{temporal}' not supported")
    frequency = SAMPLING[temporal][0]

    os.makedirs(args.outdir, exist_ok=True)
    dataset_info = dict(
        DATASET_INFO,
        outpath=args.outdir,
        frequency=frequency,
        activity_id=args.activity,
        experiment_id=args.experiment,
        institution_id=args.institution_id,
        source_id=args.source_id,
    )
    input_json = os.path.join(args.outdir, "input.json")
    with open(input_json, "w") as fh:
        json.dump(dataset_info, fh, indent=2)

    cmor.setup(inpath="tables", netcdf_file_action=cmor.CMOR_REPLACE,
               logfile=os.path.join(args.outdir, "cmor.log"))
    cmor.dataset_json(input_json)
    cmor.load_table(args.table)

    ids, shape, ps = make_axes(entry["dimensions"], axes_def, temporal)
    var = cmor.variable(args.variable, entry["units"], ids, positive=entry["positive"] or None)
    cmor.write(var, numpy.full(shape, 1.0))
    if ps is not None:
        ps_id, ps_shape = ps
        cmor.write(ps_id, numpy.full(ps_shape, P0), store_with=var)
    filename = cmor.close(var, file_name=True)
    print("Wrote", filename)

    with netCDF4.Dataset(filename) as nc:
        problems = []
        if entry["out_name"] not in nc.variables:
            problems.append(f"variable {entry['out_name']} missing")
        for attr, expected in (("branded_variable", args.variable),
                               ("activity_id", args.activity),
                               ("experiment_id", args.experiment),
                               ("frequency", frequency)):
            if getattr(nc, attr, None) != expected:
                problems.append(f"{attr}={getattr(nc, attr, None)!r}, expected {expected!r}")
    if problems:
        sys.exit("; ".join(problems))


if __name__ == "__main__":
    if not os.path.exists(CVS_FILE):
        sys.exit(f"{CVS_FILE} missing; run scripts/apply_local_cvs.py first")
    main()
