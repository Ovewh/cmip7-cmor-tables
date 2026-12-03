"""
Merge local (non-CMIP7) CV additions into the upstream CMOR CVs file.

`tables-cvs/cmor-cvs.json` is regenerated upstream several times a day, so it
must never be edited by hand. Local additions (new activities, experiments,
source_ids, ...) live in overlay files under `tables-cvs/local/` and are merged
into a separate CVs file (`tables-cvs/cmor-cvs-local.json`) by this script,
which is what CMOR is then pointed at via `_controlled_vocabulary_file`.

An overlay file has the same layout as the "CV" block of `cmor-cvs.json`,
containing only the entries to add, e.g.

    {"activity_id": {"SATACI": "..."}, "experiment_id": {"sataci-base": {...}}}

Overlays may only add entries; redefining an entry that already exists upstream
is an error, so upstream changes that clash with local ones are caught.

Usage (from the repository root):

    python scripts/apply_local_cvs.py
    python scripts/apply_local_cvs.py --overlay tables-cvs/local/other.json --out my-cvs.json
"""

import argparse
import json
import sys
from pathlib import Path

CMOR_MAX_STRING_LENGTH = 1023

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE = REPO_ROOT / "tables-cvs" / "cmor-cvs.json"
DEFAULT_OVERLAYS = sorted((REPO_ROOT / "tables-cvs" / "local").glob("*.json"))
DEFAULT_OUT = REPO_ROOT / "tables-cvs" / "cmor-cvs-local.json"

EXPERIMENT_FIELDS = {
    "activity_id",
    "description",
    "end_year",
    "experiment",
    "experiment_id",
    "min_number_yrs_per_sim",
    "parent_activity_id",
    "parent_experiment_id",
    "start_year",
    "tier",
}


def merge(cv: dict, overlay: dict, overlay_name: str, errors: list[str]) -> set[str]:
    """Add the overlay's entries to `cv` in place; return the collections touched."""
    touched = set()
    for collection, additions in overlay.items():
        where = f"{overlay_name}: {collection}"
        if collection not in cv:
            errors.append(f"{where}: no such collection in the upstream CVs")
            continue

        existing = cv[collection]
        if isinstance(existing, dict) and isinstance(additions, dict):
            for key, value in additions.items():
                if key in existing:
                    errors.append(f"{where}: '{key}' already exists upstream")
                else:
                    existing[key] = value
        elif isinstance(existing, list) and isinstance(additions, list):
            for value in additions:
                if value in existing:
                    errors.append(f"{where}: '{value}' already exists upstream")
                else:
                    existing.append(value)
        else:
            errors.append(
                f"{where}: upstream is a {type(existing).__name__}, "
                f"overlay is a {type(additions).__name__}"
            )
            continue
        touched.add(collection)
    return touched


def check_experiments(cv: dict, names: list[str], errors: list[str]) -> None:
    activities = cv["activity_id"]
    experiments = cv["experiment_id"]
    for name in names:
        exp = experiments[name]
        where = f"experiment_id: {name}"

        missing = EXPERIMENT_FIELDS - exp.keys()
        extra = exp.keys() - EXPERIMENT_FIELDS
        if missing:
            errors.append(f"{where}: missing fields {sorted(missing)}")
        if extra:
            errors.append(f"{where}: unexpected fields {sorted(extra)}")

        list_fields = ("activity_id", "parent_activity_id", "parent_experiment_id")
        bad_types = [f for f in list_fields if f in exp and not isinstance(exp[f], list)]
        for field in bad_types:
            errors.append(f"{where}: '{field}' must be a list, e.g. {json.dumps([exp[field]])}")
        if missing or bad_types:
            continue  # the remaining checks need complete, well-typed entries

        if "_" in name:
            # '_' separates the components of CMIP7 filenames
            errors.append(f"{where}: experiment_id must not contain '_'")
        if exp.get("experiment_id") != name:
            errors.append(f"{where}: 'experiment_id' field is {exp.get('experiment_id')!r}")

        for activity in sorted(set(exp.get("activity_id", []) + exp.get("parent_activity_id", []))):
            if activity not in activities:
                errors.append(f"{where}: activity '{activity}' is not in activity_id")

        parents = exp.get("parent_experiment_id", [])
        if len(parents) != len(exp.get("parent_activity_id", [])):
            errors.append(f"{where}: parent_activity_id and parent_experiment_id differ in length")
        for parent in parents:
            if parent == name:
                errors.append(f"{where}: an experiment cannot be its own parent (use [] for no parent)")
            elif parent not in experiments:
                errors.append(f"{where}: parent experiment '{parent}' is not in experiment_id")

        if not isinstance(exp.get("tier"), int):
            errors.append(f"{where}: 'tier' must be an integer")
        for field in ("start_year", "end_year", "min_number_yrs_per_sim"):
            if field in exp and not (isinstance(exp[field], int) or exp[field] == ""):
                errors.append(f"{where}: '{field}' must be an integer or \"\"")


def check_string_lengths(obj, loc: str, errors: list[str]) -> None:
    if isinstance(obj, str):
        if len(obj) > CMOR_MAX_STRING_LENGTH:
            errors.append(f"{loc}: string of length {len(obj)} exceeds CMOR's {CMOR_MAX_STRING_LENGTH}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            check_string_lengths(k, loc, errors)
            check_string_lengths(v, f"{loc}.{k}", errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            check_string_lengths(v, f"{loc}[{i}]", errors)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE, help="upstream CMOR CVs file")
    parser.add_argument(
        "--overlay",
        type=Path,
        action="append",
        help="overlay file (repeatable; default: every tables-cvs/local/*.json)",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="merged CVs file to write")
    args = parser.parse_args()

    overlays = args.overlay or DEFAULT_OVERLAYS
    if not overlays:
        print("No overlay files found.", file=sys.stderr)
        return 1

    full = json.loads(args.base.read_text())
    cv = full["CV"]
    errors: list[str] = []
    touched: set[str] = set()
    new_experiments: list[str] = []

    for path in overlays:
        overlay = json.loads(path.read_text())
        check_string_lengths(overlay, path.name, errors)
        touched |= merge(cv, overlay, path.name, errors)
        new_experiments += [e for e in overlay.get("experiment_id", {}) if e in cv["experiment_id"]]

    check_experiments(cv, new_experiments, errors)

    if errors:
        print("Not written, because of these problems:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    # Keep the same ordering as the generated file
    for collection in touched:
        if isinstance(cv[collection], dict):
            cv[collection] = dict(sorted(cv[collection].items()))

    args.out.write_text(json.dumps(full, indent=4) + "\n")
    print(f"Wrote {args.out} ({', '.join(p.name for p in overlays)} merged into {args.base.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
