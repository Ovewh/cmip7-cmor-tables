"""
Check that CMOR can write data for a local (non-CMIP7) experiment and/or diagnostic.

Uses the merged CVs from `scripts/apply_local_cvs.py`, so run that first.
The activity is taken from the experiment's entry in the CVs.

Writes two months of constant data on a small lon/lat grid, so the variable must
be a time mean on (longitude, latitude, time) plus, optionally, singleton
coordinates such as a wavelength or `height2m` (CMOR adds those itself).

Examples (from the repository root):

    python scripts/cmor_test_local.py <output-dir> --experiment sataci-base
    python scripts/cmor_test_local.py <output-dir> --experiment sataci-base \\
        --table SATACI_aerosol.json --variable od440aer_tavg-u-hxy-u --units 1
"""

import argparse
import json
import os
import subprocess

import cmor
import numpy

CVS_FILE = "tables-cvs/cmor-cvs-local.json"

DATASET_INFO = {
    "_AXIS_ENTRY_FILE": "tables/CMIP7_coordinate.json",
    "_FORMULA_VAR_FILE": "tables/CMIP7_formula_terms.json",
    "_cmip7_option": 1,
    "_controlled_vocabulary_file": CVS_FILE,
    "calendar": "noleap",
    "drs_specs": "MIP-DRS7",
    "data_specs_version": "MIP-DS7.1.0.0",
    "forcing_index": "f1",
    "grid_label": "g100",
    "initialization_index": "i1",
    "license_id": "CC-BY-4.0",
    "nominal_resolution": "100 km",
    "physics_index": "p1",
    "realization_index": "r1",
    "tracking_prefix": "hdl:21.14107",
    "frequency": "mon",
    "region": "glb",
    "mip_era": "CMIP7",
}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n\n", 1)[1],
    )
    parser.add_argument("outdir", help="directory to write the test output to")
    parser.add_argument("--experiment", required=True, help="experiment_id to test")
    parser.add_argument("--source-id", default="CESM3")
    parser.add_argument("--institution-id", default="NCAR")
    parser.add_argument("--table", default="CMIP7_ocean.json", help="table file name in tables/")
    parser.add_argument("--variable", default="tos_tavg-u-hxy-sea", help="branded variable name")
    parser.add_argument("--units", default="degC", help="units of the test data")
    args = parser.parse_args()

    with open(CVS_FILE) as fh:
        experiment = json.load(fh)["CV"]["experiment_id"].get(args.experiment)
    if experiment is None:
        parser.error(f"'{args.experiment}' is not in {CVS_FILE}; did you run apply_local_cvs.py?")
    if experiment["parent_experiment_id"]:
        parser.error(
            "this test does not set the parent_* / branch_time_* attributes needed "
            "by an experiment with a parent; add them to DATASET_INFO"
        )

    os.makedirs(args.outdir, exist_ok=True)
    dataset_info = dict(
        DATASET_INFO,
        outpath=args.outdir,
        activity_id=experiment["activity_id"][0],
        experiment_id=args.experiment,
        institution_id=args.institution_id,
        source_id=args.source_id,
    )
    input_json = os.path.join(args.outdir, "input.json")
    with open(input_json, "w") as fh:
        json.dump(dataset_info, fh, indent=2)

    cmor.setup(inpath="tables", netcdf_file_action=cmor.CMOR_REPLACE)
    cmor.dataset_json(input_json)

    # Load by file name (not path): CMOR finds _AXIS_ENTRY_FILE relative to `inpath`
    cmor.load_table(args.table)
    axes = [
        cmor.axis("time", coord_vals=numpy.array([15.0, 45.0]),
                  cell_bounds=numpy.array([0.0, 30.0, 60.0]), units="days since 2000-01-01"),
        cmor.axis("latitude", coord_vals=numpy.array([10.0, 20.0, 30.0]),
                  cell_bounds=numpy.array([5.0, 15.0, 25.0, 35.0]), units="degrees_north"),
        cmor.axis("longitude", coord_vals=numpy.array([0.0, 90.0, 180.0, 270.0]),
                  cell_bounds=numpy.array([-45.0, 45.0, 135.0, 225.0, 315.0]), units="degrees_east"),
    ]
    var = cmor.variable(args.variable, args.units, axes)
    cmor.write(var, numpy.full((2, 3, 4), 1.0))
    filename = cmor.close(var, file_name=True)

    print("Wrote", filename)
    subprocess.run(["ncdump", "-h", filename], check=False)


if __name__ == "__main__":
    main()
