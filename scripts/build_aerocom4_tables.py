#!/usr/bin/env python3
"""Build the AeroCom Phase 4 tables and complete AeroCom-to-CMOR mapping.

The request spreadsheet remains the index of variables.  Entries already in a
CMIP7 table are reused; the small set of missing combinations and genuinely
new diagnostics is built below.  Run without arguments to write the outputs,
or with --check to verify that the repository is up to date.
"""

import argparse
import csv
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUEST = ROOT / "tables/aerocom4/AeroCom-Phase4-outputrequest-CTRL2026.csv"
SPEC = ROOT / "tables/aerocom4/aerocom4_variables.csv"
MAPPING = ROOT / "tables/aerocom4/aerocom4_mapping.csv"
TABLE_DIR = ROOT / "tables"

REQUEST_CODES = {
    "M": ("mon", False),
    "m": ("mon", False),
    "D": ("day", False),
    "3H": ("3hr", False),
    "3H (or at least daily)": ("3hr", False),
    "3H-INST": ("3hr", True),
}

ALIASES = {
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
    "rh750hPa": "hur_tavg-700hPa-hxy-air",
}

# AeroCom name -> new key, out_name, upstream out_name.
DERIVED = {
    "mmraerh2o": ("mmraerh2o_tpt-al-hxy-u", "mmraerh2o", "mmraerh2o"),
    "mmrbc": ("mmrbc_tpt-al-hxy-u", "mmrbc", "mmrbc"),
    "mmrdust": ("mmrdust_tpt-al-hxy-u", "mmrdust", "mmrdust"),
    "mmrnh4": ("mmrnh4_tpt-al-hxy-u", "mmrnh4", "mmrnh4"),
    "mmrno3": ("mmrno3_tpt-al-hxy-u", "mmrno3", "mmrno3"),
    "mmroa": ("mmroa_tpt-al-hxy-u", "mmroa", "mmroa"),
    "mmrso4": ("mmrso4_tpt-al-hxy-u", "mmrso4", "mmrso4"),
    "mmrsoa": ("mmrsoa_tpt-al-hxy-u", "mmrsoa", "mmrsoa"),
    "mmrss": ("mmrss_tpt-al-hxy-u", "mmrss", "mmrss"),
    "mmrco": ("co_tpt-al-hxy-u", "co", "co"),
    "ua200": ("ua_tavg-200hPa-hxy-air", "ua", "ua"),
    "va200": ("va_tavg-200hPa-hxy-air", "va", "va"),
    "mcu500hPa": ("mcu_tavg-500hPa-hxy-air", "mcu", "mcu"),
    "rh200hPa": ("hur_tavg-200hPa-hxy-air", "hur", "hur"),
}

MODES = ("01", "02", "04", "05", "06", "07", "08", "09", "10", "12", "13", "14")
SCONC = {
    "sconcbc": "mass_concentration_of_black_carbon_dry_aerosol_in_air",
    "sconcoa": "mass_concentration_of_particulate_organic_matter_dry_aerosol_particles_in_air",
    "sconcso4": "mass_concentration_of_sulfate_aerosol_in_air",
    "sconcss": "mass_concentration_of_seasalt_dry_aerosol_particles_in_air",
    "sconcdust": "mass_concentration_of_dust_dry_aerosol_particles_in_air",
    "sconcno3": "mass_concentration_of_nitrate_dry_aerosol_particles_in_air",
    "sconcnh4": "mass_concentration_of_ammonium_dry_aerosol_particles_in_air",
    "sconcsoa": "mass_concentration_of_secondary_particulate_organic_matter_dry_aerosol_particles_in_air",
}

# Standard-name overrides.  Generic but valid CF names are used where CF has
# no name for the model-defined AeroCom diagnostic.
STANDARD_NAMES = {
    "abs440aer": "atmosphere_absorption_optical_thickness_due_to_ambient_aerosol_particles",
    "abs870aer": "atmosphere_absorption_optical_thickness_due_to_ambient_aerosol_particles",
    "od440aer": "atmosphere_optical_thickness_due_to_ambient_aerosol_particles",
    "od870aer": "atmosphere_optical_thickness_due_to_ambient_aerosol_particles",
    "abs550dryaer": "atmosphere_absorption_optical_thickness_due_to_ambient_aerosol_particles",
    "od550dryaer": "atmosphere_optical_thickness_due_to_ambient_aerosol_particles",
    "ac550aer": "volume_absorption_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ac550bc": "volume_absorption_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ac550dryaer": "volume_absorption_coefficient_of_radiative_flux_in_air_due_to_dry_aerosol_particles",
    "ac550rh40aer": "volume_absorption_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ac550rh85aer": "volume_absorption_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550bc": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550dryaer": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550dust": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550no3": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550oa": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550so4": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550ss": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550rh40aer": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "ec550rh85aer": "volume_extinction_coefficient_of_radiative_flux_in_air_due_to_ambient_aerosol_particles",
    "aernuclrate": "atmosphere_number_content_of_aerosol_particles",
    "aoa": "tracer_lifetime",
    "chepmsa": "tendency_of_atmosphere_mass_content_of_methanesulfonic_acid_dry_aerosol_particles_due_to_net_chemical_production",
    "cldhgh": "high_type_cloud_area_fraction",
    "cldlow": "low_type_cloud_area_fraction",
    "cldmed": "medium_type_cloud_area_fraction",
    "conccn<mode>": "number_concentration_of_aerosol_particles_in_air",
    "conccn3": "number_concentration_of_nucleation_mode_ambient_aerosol_particles_in_air",
    "conccn10": "number_concentration_of_ambient_aerosol_particles_in_air",
    "conccn60": "number_concentration_of_ambient_aerosol_particles_in_air",
    "conccn100": "number_concentration_of_ambient_aerosol_particles_in_air",
    "conccn500": "number_concentration_of_ambient_aerosol_particles_in_air",
    "dh": "cell_thickness",
    "emimtp": "tendency_of_atmosphere_mass_content_of_monoterpenes_due_to_emission",
    "icc": "cloud_area_fraction",
    "icnc_vert": "atmosphere_number_content_of_ice_crystals",
    "loaddms": "atmosphere_mass_content_of_dimethyl_sulfide",
    "loadhno3": "atmosphere_mass_content_of_nitric_acid",
    "loadlt10du": "atmosphere_mass_content_of_dust_dry_aerosol_particles",
    "loadlt1du": "atmosphere_mass_content_of_dust_dry_aerosol_particles",
    "loadlt1ss": "atmosphere_mass_content_of_seasalt_dry_aerosol_particles",
    "loadlt25du": "atmosphere_mass_content_of_dust_dry_aerosol_particles",
    "loadlt25ss": "atmosphere_mass_content_of_seasalt_dry_aerosol_particles",
    "loadmsa": "atmosphere_mass_content_of_sulfur_dioxide",
    "loadnh3": "atmosphere_mass_content_of_ammonia",
    "loadso2": "atmosphere_mass_content_of_sulfur_dioxide",
    "mmr<mode>": "mass_fraction_of_pm10_dry_aerosol_particles_in_air",
    "mmrco50": "mole_fraction_of_carbon_monoxide_in_air",
    "mtp": "mole_fraction_of_biogenic_nmvoc_expressed_as_carbon_in_air",
    "nh3": "mole_fraction_of_ammonia_in_air",
    "reffclitop": "effective_radius_of_stratiform_cloud_ice_particles",
    "rho": "air_density",
    "shiptrack_nd": "atmosphere_number_content_of_cloud_droplets",
}

ATMOS_NAMES = {"cldhgh", "cldlow", "cldmed", "icc", "icnc_vert", "reffclitop", "rho", "dh", "shiptrack_nd"}
CHEM_NAMES = {"mtp", "nh3", "emimtp"}


def load_upstream():
    by_key = {}
    by_out = {}
    tables = {}
    for path in sorted(TABLE_DIR.glob("CMIP7_*.json")):
        data = json.loads(path.read_text())
        entries = data.get("variable_entry", {})
        if not entries:
            continue
        tables[path.name] = data
        for key, entry in entries.items():
            by_key[key] = (path.name, entry)
            by_out.setdefault(entry["out_name"], []).append((path.name, key, entry))
    return by_key, by_out, tables


def request_rows():
    with REQUEST.open(newline="") as fh:
        records = list(csv.reader(fh))
    result = []
    for number, row in enumerate(records, start=1):
        if number < 6 or not row or not row[0].strip() or row[5].strip() == "Coordinate":
            continue
        req = set()
        for value in row[13:]:
            if value.strip():
                if value.strip() not in REQUEST_CODES:
                    raise ValueError(f"row {number}: unknown request {value.strip()!r}")
                req.add(REQUEST_CODES[value.strip()])
        result.append({
            "csv_row": number,
            "name": row[0].strip(),
            "standard_name": row[2].strip(),
            "units": row[3].strip(),
            "comment": row[4].strip(),
            "dimensions": row[5].strip(),
            "requests": req,
        })
    return result


def temporal_parts(key):
    out, suffix = key.split("_", 1)
    temporal, vertical, horizontal, area = suffix.split("-")
    return out, temporal, vertical, horizontal, area


def best_upstream(name, rows, temporal, dim):
    candidates = []
    for table, key, entry in rows:
        _, t, vertical, horizontal, _ = temporal_parts(key)
        if t != temporal and not (temporal == "tavg" and t == "ti"):
            continue
        score = 100 if horizontal == "hxy" else 0
        is_3d = dim == "3D"
        if is_3d and vertical in ("al", "alh"):
            score += 50
        elif not is_3d and vertical not in ("al", "alh"):
            score += 30
        if vertical == "u":
            score += 10
        candidates.append((score, table, key, entry))
    if not candidates:
        return None
    return max(candidates, key=lambda item: (item[0], item[1]))[1:]


def frequencies_string(values):
    return " ".join(sorted({f for f, _ in values}))


def entry_new(row, out_name, inst=False, extra_axis=None, vertical=None, units=None,
              standard_name=None, realm=None, extra_comment=""):
    source_std = standard_name or STANDARD_NAMES.get(row["name"])
    if not source_std:
        source_std = row["standard_name"]
    unit = units or row["units"] or "1"
    unit = {"%": "1", "ms-1": "m s-1", "m": "kg kg-1" if row["name"] == "mmr<mode>" else "m"}.get(unit, unit)
    temporal = "tpt" if inst else "tavg"
    dims = row["dimensions"]
    if dims == "3D":
        vertical = vertical or "al"
        dimensions = ["longitude", "latitude", "alevel"]
    else:
        vertical = vertical or "u"
        dimensions = ["longitude", "latitude"]
    if extra_axis:
        dimensions.append(extra_axis)
        if vertical == "u":
            vertical = (
                "h2m" if extra_axis == "height2m"
                else {"lambda440nm": "u", "lambda870nm": "u"}.get(extra_axis, "u")
            )
    dimensions.append("time1" if inst else "time")
    # Stable CMIP ordering: singleton diagnostics precede time.
    if extra_axis:
        dimensions.remove("time1" if inst else "time")
        dimensions.append("time1" if inst else "time")
    key = f"{out_name}_{temporal}-{vertical}-hxy-u"
    comment = "AeroCom Phase 4 diagnostic"
    if row["comment"]:
        comment += f": {row['comment']}"
    if extra_comment:
        comment += f"; {extra_comment}"
    long_name = row["name"]
    if extra_axis == "lambda440nm":
        long_name += " at 440nm"
    elif extra_axis == "lambda870nm":
        long_name += " at 870nm"
    return key, {
        "cell_measures": "area: areacella",
        "cell_methods": "area: mean time: point" if inst else "area: time: mean",
        "comment": comment,
        "dimensions": dimensions,
        "long_name": long_name,
        "modeling_realm": realm or "aerosol",
        "out_name": out_name,
        "positive": "",
        "standard_name": source_std,
        "units": unit,
    }


def make_axis(template, value, long_name):
    axis = deepcopy(template)
    axis["long_name"] = long_name
    axis["value"] = str(value)
    return axis


def build(preserve_existing=True):
    by_key, by_out, upstream_tables = load_upstream()
    coord = json.loads((TABLE_DIR / "CMIP7_coordinate.json").read_text())["axis_entry"]
    rows = request_rows()
    tables = {}
    mapping = []
    spec = []
    all_new = {}

    def add_mapping(row, action, table, key, requests):
        mapping.append({
            "csv_row": row["csv_row"], "aerocom_name": row["name"], "action": action,
            "table": table, "branded_key": key, "frequency": frequencies_string(requests),
        })
        spec.append({
            "csv_row": row["csv_row"], "aerocom_name": row["name"], "action": action,
            "realm": table.removeprefix("CMIP7_").removeprefix("AEROCOM4_").removesuffix(".json"),
            "branded_keys": key, "frequency": frequencies_string(requests),
        })

    # New axes are accumulated per table from the entries using them.
    for row in rows:
        name = row["name"]
        avg_req = {(f, i) for f, i in row["requests"] if not i}
        inst_req = {(f, i) for f, i in row["requests"] if i}

        if name in ALIASES:
            key = ALIASES[name]
            table = by_key[key][0]
            add_mapping(row, "cmip7-alias", table, key, row["requests"])
            continue

        if name in DERIVED:
            new_key, out_name, source_out = DERIVED[name]
            temporal = temporal_parts(new_key)[1]
            realm_source = by_out[source_out][0]
            source = best_upstream(source_out, by_out[source_out], "tavg", row["dimensions"])
            if source is None:
                source = realm_source
            table, _, template = source
            entry = deepcopy(template)
            entry["out_name"] = out_name
            entry["modeling_realm"] = template["modeling_realm"]
            if temporal == "tpt":
                entry["dimensions"] = ["longitude", "latitude", "alevel", "time1"]
                entry["cell_methods"] = "area: mean time: point"
            else:
                entry["dimensions"] = [
                    "longitude", "latitude",
                    *(["alevel"] if temporal_parts(new_key)[2] == "al" else []),
                    "time",
                ]
                if temporal_parts(new_key)[2] not in ("al", "alh", "u"):
                    pressure = temporal_parts(new_key)[2]
                    entry["dimensions"].insert(2, f"p{pressure[:-3]}")
                entry["cell_methods"] = "area: time: mean"
            entry["cell_measures"] = "area: areacella"
            realm = table.removeprefix("CMIP7_").removesuffix(".json")
            all_new[new_key] = (f"AEROCOM4_{realm}.json", entry)
            req = inst_req if temporal == "tpt" else avg_req
            add_mapping(row, "derive", f"AEROCOM4_{realm}.json", new_key, req)
            # MMR requests often also request a monthly mean; reuse upstream.
            if avg_req and temporal == "tpt":
                picked = best_upstream(source_out, by_out[source_out], "tavg", row["dimensions"])
                if picked:
                    ptable, pkey, _ = picked
                    add_mapping(row, "cmip7", ptable, pkey, avg_req)
            continue

        if name in by_out:
            # Build one CMIP7 map for each requested temporal kind.
            wanted = [(False, avg_req)] if avg_req else []
            wanted += [(True, inst_req)] if inst_req else []
            if not wanted:
                fixed = [x for x in by_out[name] if temporal_parts(x[1])[1] == "ti"]
                wanted = [(False, set())]
            for inst, req in wanted:
                picked = best_upstream(name, by_out[name], "tpt" if inst else "tavg", row["dimensions"])
                if picked:
                    table, key, _ = picked
                    add_mapping(row, "cmip7", table, key, req)
                    continue
                # A sampling variant missing upstream is derived in the local table.
                source = best_upstream(name, by_out[name], "tavg", row["dimensions"]) or by_out[name][0]
                table0, key0, template = source
                _, _, vertical, horizontal, area = temporal_parts(key0)
                new_key = f"{name}_{'tpt' if inst else 'tavg'}-{vertical}-{horizontal}-{area}"
                entry = deepcopy(template)
                entry["dimensions"] = [
                    d for d in entry["dimensions"] if d not in ("time", "time1")
                ] + ["time1" if inst else "time"]
                entry["cell_methods"] = "area: mean time: point" if inst else "area: time: mean"
                entry["cell_measures"] = "area: areacella"
                table_name = f"AEROCOM4_{table0.removeprefix('CMIP7_').removesuffix('.json')}.json"
                all_new[new_key] = (table_name, entry)
                add_mapping(row, "derive", table_name, new_key, req)
            continue

        # Genuine new row, including the three deliberate expansions.
        specs = []
        if name == "conccn<mode>":
            specs = [(f"conccnmode{mode}", "3D") for mode in MODES]
        elif name == "mmr<mode>":
            specs = [(f"mmrmode{mode}", "3D") for mode in MODES]
        elif name == "sconcdust":
            specs = [(out, "2Dsurface") for out in SCONC]
        elif name == "icc":
            out = "iccice" if "ice" in row["standard_name"].lower() and "liquid" not in row["standard_name"].lower() else "iccliq"
            specs = [(out, row["dimensions"])]
        elif name == "icnc_vert":
            specs = [("icncvert", row["dimensions"])]
        elif name == "shiptrack_nd":
            specs = [("shiptracknd", row["dimensions"])]
        else:
            specs = [(name, row["dimensions"])]

        realm = "atmos" if name in ATMOS_NAMES else "atmosChem" if name in CHEM_NAMES else "aerosol"
        table_name = f"AEROCOM4_{realm}.json"
        for out_name, dims_kind in specs:
            work = dict(row, dimensions=dims_kind)
            extra_axis = None
            std = STANDARD_NAMES.get(name)
            units = None
            vertical = None
            comment = ""
            if name in ("abs440aer", "od440aer"):
                extra_axis = "lambda440nm"
            elif name in ("abs870aer", "od870aer"):
                extra_axis = "lambda870nm"
            elif name in ("abs550dryaer", "od550dryaer"):
                extra_axis = "lambda550nm"
            elif name.startswith("ac550rh40") or name.startswith("ec550rh40"):
                extra_axis = "hur40pct"
            elif name.startswith("ac550rh85") or name.startswith("ec550rh85"):
                extra_axis = "hur85pct"
            elif name in {"ccn005", "ccn008", "ccn012", "ccn03", "ccn045", "ccn06", "ccn075"}:
                ss = {"ccn005": "100p05pct", "ccn008": "100p08pct", "ccn012": "100p12pct",
                      "ccn03": "100p3pct", "ccn045": "100p45pct", "ccn06": "100p6pct",
                      "ccn075": "100p75pct"}[name]
                extra_axis = f"hur{ss}"
                std = "number_concentration_of_cloud_condensation_nuclei_assuming_reference_relative_humidity"
            elif name == "sconcdust":
                extra_axis = "height2m"
                units = "kg m-3"
                std = SCONC[out_name]
                comment = f"Near-surface {out_name[5:]} concentration"
            elif name == "conccn<mode>":
                comment = f"OsloAero mode {out_name[-2:]}"
            elif name == "mmr<mode>":
                units = "kg kg-1"
                comment = f"OsloAero mode {out_name[-2:]}"
            elif name == "conccn3":
                extra_axis = "diameter3nm"
                std = "number_concentration_of_ambient_aerosol_particles_in_air"
            elif name in ("conccn10", "conccn60", "conccn100", "conccn500"):
                number = name.removeprefix("conccn")
                extra_axis = f"diameter{number}nm"
            elif name == "icnc_vert":
                units = "m-2"
            elif name == "shiptrack_nd":
                units = "m-2"
            if name == "mmrco50":
                comment = "Artificial carbon monoxide tracer with a fixed 50-day lifetime"
            elif name == "icnc_vert":
                comment = "In-cloud cloud-top ice crystal number"
            elif name == "shiptrack_nd":
                comment = "Cloud-top droplet number in the ship-track aerosol perturbation"

            variants = [(False, avg_req)] if avg_req else []
            variants += [(True, inst_req)] if inst_req else []
            if not variants:
                variants = [(False, set())]
            for inst, req in variants:
                key, entry = entry_new(
                    work, out_name, inst=inst, extra_axis=extra_axis,
                    units=units, standard_name=std, realm=realm, extra_comment=comment,
                )
                if name == "aernuclrate":
                    entry["units"] = "m-3 s-1"
                all_new[key] = (table_name, entry)
                add_mapping(row, "new", table_name, key, req)

    # Axis definitions.
    axes = {}
    axes["lambda440nm"] = make_axis(coord["lambda550nm"], "440.0", "Radiation Wavelength 440 nanometers")
    axes["lambda870nm"] = make_axis(coord["lambda550nm"], "870.0", "Radiation Wavelength 870 nanometers")
    axes["hur40pct"] = make_axis(coord["hur100p2pct"], "40.0", "Relative Humidity 40 percent")
    axes["hur85pct"] = make_axis(coord["hur100p2pct"], "85.0", "Relative Humidity 85 percent")
    for axis_name, value in {
        "hur100p05pct": "100.05", "hur100p08pct": "100.08", "hur100p12pct": "100.12",
        "hur100p3pct": "100.3", "hur100p45pct": "100.45", "hur100p6pct": "100.6",
        "hur100p75pct": "100.75",
    }.items():
        axes[axis_name] = make_axis(coord["hur100p2pct"], value, f"Relative Humidity {value} percent")
    for number in ("3", "10", "60", "100", "500"):
        axis = make_axis(coord["lambda550nm"], number, f"Aerosol Particle Diameter {number} nanometers")
        axis.update(out_name="diameter", standard_name="aerosol_particle_diameter", units="nm")
        axes[f"diameter{number}nm"] = axis

    for table_name in (f"AEROCOM4_{realm}.json" for realm in ("aerosol", "atmos", "atmosChem")):
        realm = table_name.removeprefix("AEROCOM4_").removesuffix(".json")
        base = upstream_tables[f"CMIP7_{realm}.json"]["Header"]
        header = deepcopy(base)
        header["table_id"] = f"AEROCOM4_{realm}"
        header["checksum"] = ""
        tables[table_name] = {"Header": header, "axis_entry": {}, "variable_entry": {}}
    for key, (table, entry) in sorted(all_new.items()):
        tables[table]["variable_entry"][key] = entry
        used = set(entry["dimensions"])
        tables[table]["axis_entry"].update({a: axes[a] for a in used if a in axes})

    if preserve_existing:
        # AEROCOM4-only metadata is deliberately editable by hand.  Keep those
        # values on normal regenerations; --force refreshes them from the
        # generator definitions.
        for table_name, table in tables.items():
            path = TABLE_DIR / table_name
            if not path.exists():
                continue
            existing = json.loads(path.read_text())
            for collection in ("axis_entry", "variable_entry"):
                for key in set(table[collection]) & set(existing.get(collection, {})):
                    table[collection][key] = existing[collection][key]

    mapping.sort(key=lambda r: (r["csv_row"], r["branded_key"]))
    spec.sort(key=lambda r: (r["csv_row"], r["branded_keys"]))
    return tables, mapping, spec


def write_csv(path, rows, fields):
    from io import StringIO
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--force", action="store_true",
                        help="replace hand-edited AEROCOM4 axes and entries")
    args = parser.parse_args()
    tables, mapping, spec = build(preserve_existing=not args.force)
    outputs = {
        TABLE_DIR / name: json.dumps(table, indent=4, sort_keys=True) + "\n"
        for name, table in tables.items()
    }
    outputs[MAPPING] = write_csv(
        MAPPING, mapping,
        ["csv_row", "aerocom_name", "action", "table", "branded_key", "frequency"],
    )
    outputs[SPEC] = write_csv(
        SPEC, spec,
        ["csv_row", "aerocom_name", "action", "realm", "branded_keys", "frequency"],
    )
    stale = [path for path, content in outputs.items()
             if not path.exists() or path.read_text() != content]
    if args.check:
        if stale:
            print("AEROCOM4 outputs are stale: " + ", ".join(str(p.relative_to(ROOT)) for p in stale),
                  file=sys.stderr)
            return 1
        return 0
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    print("Wrote " + ", ".join(str(path.relative_to(ROOT)) for path in sorted(outputs)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
