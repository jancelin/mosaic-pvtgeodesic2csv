import argparse
import csv
import math
import struct
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


GPS_EPOCH = datetime(1980, 1, 6, tzinfo=timezone.utc)
GPS_UTC_OFFSET_SECONDS = 18
DO_NOT_USE_FLOAT = -2e10

BLOCK_PVTGEODETIC = 4007
BLOCK_POSCOVGEODETIC = 5906
BLOCK_VELCOVGEODETIC = 5908
BLOCK_BASEVECTORGEOD = 4028
BLOCK_POSLOCAL = 4052

MODE_MAP = {
    0: "NO_PVT",
    1: "STANDALONE",
    2: "DIFFERENTIAL",
    3: "FIXED_LOCATION",
    4: "RTK_FIXED",
    5: "RTK_FLOAT",
    6: "SBAS",
    7: "MB_RTK_FIXED",
    8: "MB_RTK_FLOAT",
    10: "PPP",
}

ERROR_MAP = {
    0: "NO_ERROR",
    1: "NOT_ENOUGH_MEAS",
    2: "NO_EPHEMERIS",
    3: "DOP_TOO_LARGE",
    4: "RESIDUALS_TOO_LARGE",
    5: "NO_CONVERGENCE",
    6: "NOT_ENOUGH_MEAS_AFTER_REJECTION",
    7: "EXPORT_PROHIBITED",
    8: "NO_DIFF_CORR",
    9: "BASE_COORD_UNAVAILABLE",
    10: "RTK_FIXED_REQUIRED",
    17: "LOCAL_DATUM_UNKNOWN",
}

TIME_SYSTEM_MAP = {
    0: "GPS",
    1: "GAL",
    3: "GLO",
    4: "BDS",
    5: "QZS",
    100: "FUGRO",
}

DATUM_MAP = {
    0: "WGS84/ITRS",
    19: "BASE_DATUM",
    30: "ETRS89(ETRF2000)",
    31: "NAD83(2011)",
    32: "NAD83(PA11)",
    33: "NAD83(MA11)",
    34: "GDA94(2010)",
    35: "GDA2020",
    36: "JGD2011",
    250: "USER_DATUM_1",
    251: "USER_DATUM_2",
    255: "UNKNOWN",
}


def valid_float(value):
    return value is not None and value > DO_NOT_USE_FLOAT / 2


def maybe_deg(rad):
    return math.degrees(rad) if valid_float(rad) else None


def maybe_sqrt(value):
    return math.sqrt(value) if valid_float(value) and value >= 0 else None


def gpsweek_tow_to_utc(wnc, tow_ms):
    gps_dt = GPS_EPOCH + timedelta(weeks=wnc, milliseconds=tow_ms)
    return gps_dt - timedelta(seconds=GPS_UTC_OFFSET_SECONDS)


def format_datetime_utc(dt_utc):
    # Format volontairement simple pour Excel / QGIS
    return dt_utc.strftime("%Y-%m-%d %H:%M:%S")


def mode_label(mode):
    return MODE_MAP.get(mode & 0x0F, f"MODE_{mode & 0x0F}")


def error_label(err):
    return ERROR_MAP.get(err, f"ERR_{err}")


def fmt_csv(value, digits=6):
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return value


def parse_pvtgeodetic(payload, length):
    row = {
        "tow_ms": struct.unpack_from("<I", payload, 0)[0],
        "wnc": struct.unpack_from("<H", payload, 4)[0],
        "mode": payload[6],
        "error": payload[7],
        "lat_rad": struct.unpack_from("<d", payload, 8)[0],
        "lon_rad": struct.unpack_from("<d", payload, 16)[0],
        "height_ellipsoid_m": struct.unpack_from("<d", payload, 24)[0],
        "undulation_m": struct.unpack_from("<f", payload, 32)[0],
        "vn_mps": struct.unpack_from("<f", payload, 36)[0],
        "ve_mps": struct.unpack_from("<f", payload, 40)[0],
        "vu_mps": struct.unpack_from("<f", payload, 44)[0],
        "cog_deg": struct.unpack_from("<f", payload, 48)[0],
        "rx_clk_bias_ms": struct.unpack_from("<d", payload, 52)[0],
        "rx_clk_drift_ppm": struct.unpack_from("<f", payload, 60)[0],
        "time_system": payload[64],
        "datum": payload[65],
        "nr_sv": payload[66],
        "wa_corr_info": payload[67],
        "reference_id": struct.unpack_from("<H", payload, 68)[0],
        "mean_corr_age_s": struct.unpack_from("<H", payload, 70)[0] / 100.0,
        "signal_info": struct.unpack_from("<I", payload, 72)[0],
    }

    if length >= 96:
        row.update({
            "alert_flag": payload[76],
            "nr_bases": payload[77],
            "ppp_info": struct.unpack_from("<H", payload, 78)[0],
            "latency_s": struct.unpack_from("<H", payload, 80)[0] / 10000.0,
            "h_accuracy_m": struct.unpack_from("<H", payload, 82)[0] / 100.0,
            "v_accuracy_m": struct.unpack_from("<H", payload, 84)[0] / 100.0,
            "misc": payload[86],
        })

    row["lat_deg"] = maybe_deg(row["lat_rad"])
    row["lon_deg"] = maybe_deg(row["lon_rad"])
    row["height_msl_approx_m"] = (
        row["height_ellipsoid_m"] - row["undulation_m"]
        if valid_float(row["height_ellipsoid_m"]) and valid_float(row["undulation_m"])
        else None
    )
    row["fix_mode"] = mode_label(row["mode"])
    row["error_label"] = error_label(row["error"])
    row["time_system_label"] = TIME_SYSTEM_MAP.get(row["time_system"], str(row["time_system"]))
    row["datum_label"] = DATUM_MAP.get(row["datum"], str(row["datum"]))

    return row


def parse_poscov_geodetic(payload, length):
    vals = struct.unpack_from("<10f", payload, 8)
    return {
        "tow_ms": struct.unpack_from("<I", payload, 0)[0],
        "wnc": struct.unpack_from("<H", payload, 4)[0],
        "sigma_lat_m": maybe_sqrt(vals[0]),
        "sigma_lon_m": maybe_sqrt(vals[1]),
        "sigma_h_m": maybe_sqrt(vals[2]),
    }


def parse_velcov_geodetic(payload, length):
    vals = struct.unpack_from("<10f", payload, 8)
    return {
        "tow_ms": struct.unpack_from("<I", payload, 0)[0],
        "wnc": struct.unpack_from("<H", payload, 4)[0],
        "sigma_vn_mps": maybe_sqrt(vals[0]),
        "sigma_ve_mps": maybe_sqrt(vals[1]),
        "sigma_vu_mps": maybe_sqrt(vals[2]),
    }


def parse_basevector_geod(payload, length):
    tow_ms = struct.unpack_from("<I", payload, 0)[0]
    wnc = struct.unpack_from("<H", payload, 4)[0]
    n = payload[6]
    sb_length = payload[7]
    vectors = []

    base_off = 8
    for idx in range(n):
        off = base_off + idx * sb_length
        if off + sb_length > len(payload) or sb_length < 52:
            break

        delta_e = struct.unpack_from("<d", payload, off + 4)[0]
        delta_n = struct.unpack_from("<d", payload, off + 12)[0]
        delta_u = struct.unpack_from("<d", payload, off + 20)[0]
        az_raw = struct.unpack_from("<H", payload, off + 40)[0]
        el_raw = struct.unpack_from("<h", payload, off + 42)[0]
        ref_id = struct.unpack_from("<H", payload, off + 44)[0]
        corr_age_raw = struct.unpack_from("<H", payload, off + 46)[0]

        delta_e = delta_e if valid_float(delta_e) else None
        delta_n = delta_n if valid_float(delta_n) else None
        delta_u = delta_u if valid_float(delta_u) else None

        base_length_m = None
        if delta_e is not None and delta_n is not None and delta_u is not None:
            base_length_m = math.sqrt(delta_e ** 2 + delta_n ** 2 + delta_u ** 2)

        vectors.append({
            "base_reference_id": None if ref_id == 65535 else ref_id,
            "base_delta_e_m": delta_e,
            "base_delta_n_m": delta_n,
            "base_delta_u_m": delta_u,
            "base_length_m": base_length_m,
            "base_azimuth_deg": None if az_raw == 65535 else az_raw / 100.0,
            "base_elevation_deg": None if el_raw == -32768 else el_raw / 100.0,
            "base_corr_age_s": None if corr_age_raw == 65535 else corr_age_raw / 100.0,
        })

    return {
        "tow_ms": tow_ms,
        "wnc": wnc,
        "base_count": n,
        "vectors": vectors,
    }


def parse_sbf_file(path):
    data = Path(path).read_bytes()
    i = 0
    counts = defaultdict(int)
    epochs = {}

    while i + 8 <= len(data):
        if data[i] != 0x24 or data[i + 1] != 0x40:
            i += 1
            continue

        _crc, block_id, length = struct.unpack_from("<HHH", data, i + 2)

        if length < 8 or (i + length) > len(data) or (length % 4) != 0:
            i += 1
            continue

        block_num = block_id & 0x1FFF
        payload = data[i + 8:i + length]

        parsed = None
        kind = None

        if block_num == BLOCK_PVTGEODETIC and len(payload) >= 76:
            parsed = parse_pvtgeodetic(payload, length)
            kind = "pvt"
        elif block_num == BLOCK_POSCOVGEODETIC and len(payload) >= 48:
            parsed = parse_poscov_geodetic(payload, length)
            kind = "poscov"
        elif block_num == BLOCK_VELCOVGEODETIC and len(payload) >= 48:
            parsed = parse_velcov_geodetic(payload, length)
            kind = "velcov"
        elif block_num == BLOCK_BASEVECTORGEOD and len(payload) >= 8:
            parsed = parse_basevector_geod(payload, length)
            kind = "basevec"
        elif block_num == BLOCK_POSLOCAL:
            # Compté, mais non exploité dans le CSV final si inutilisable
            counts[block_num] += 1
            i += length
            continue

        if parsed is not None:
            counts[block_num] += 1
            key = (parsed["wnc"], parsed["tow_ms"])
            utc_dt = gpsweek_tow_to_utc(parsed["wnc"], parsed["tow_ms"])

            epoch = epochs.setdefault(key, {
                "wnc": parsed["wnc"],
                "tow_ms": parsed["tow_ms"],
                "utc_dt": utc_dt,
                "pvt": None,
                "poscov": None,
                "velcov": None,
                "basevec": None,
            })
            epoch[kind] = parsed

        i += length

    return epochs, counts


def build_csv_rows(epochs):
    rows = []
    for key in sorted(epochs.keys()):
        epoch = epochs[key]
        pvt = epoch["pvt"]
        poscov = epoch["poscov"]
        velcov = epoch["velcov"]
        basevec = epoch["basevec"]

        first_base = None
        base_count = 0
        if basevec:
            base_count = basevec.get("base_count", 0)
            vectors = basevec.get("vectors", [])
            if vectors:
                first_base = vectors[0]

        row = {
            "datetime_utc": format_datetime_utc(epoch["utc_dt"]),
            "gps_week": epoch["wnc"],
            "tow_ms": epoch["tow_ms"],

            "fix_mode": pvt["fix_mode"] if pvt else "",
            "error": pvt["error_label"] if pvt else "",
            "time_system": pvt["time_system_label"] if pvt else "",
            "datum": pvt["datum_label"] if pvt else "",

            "lat_deg": fmt_csv(pvt["lat_deg"], 9) if pvt else "",
            "lon_deg": fmt_csv(pvt["lon_deg"], 9) if pvt else "",
            "height_ellipsoid_m": fmt_csv(pvt["height_ellipsoid_m"], 3) if pvt else "",
            "height_msl_approx_m": fmt_csv(pvt["height_msl_approx_m"], 3) if pvt else "",

            "vn_mps": fmt_csv(pvt["vn_mps"], 3) if pvt else "",
            "ve_mps": fmt_csv(pvt["ve_mps"], 3) if pvt else "",
            "vu_mps": fmt_csv(pvt["vu_mps"], 3) if pvt else "",

            "nr_sv": pvt["nr_sv"] if pvt else "",
            "reference_id": pvt["reference_id"] if pvt else "",
            "mean_corr_age_s": fmt_csv(pvt["mean_corr_age_s"], 2) if pvt else "",

            "sigma_lat_m": fmt_csv(poscov["sigma_lat_m"], 3) if poscov else "",
            "sigma_lon_m": fmt_csv(poscov["sigma_lon_m"], 3) if poscov else "",
            "sigma_h_m": fmt_csv(poscov["sigma_h_m"], 3) if poscov else "",

            "sigma_vn_mps": fmt_csv(velcov["sigma_vn_mps"], 3) if velcov else "",
            "sigma_ve_mps": fmt_csv(velcov["sigma_ve_mps"], 3) if velcov else "",
            "sigma_vu_mps": fmt_csv(velcov["sigma_vu_mps"], 3) if velcov else "",

            "base_count": base_count,
            "base_reference_id": first_base["base_reference_id"] if first_base else "",
            "base_length_m": fmt_csv(first_base["base_length_m"], 3) if first_base else "",
            "base_delta_e_m": fmt_csv(first_base["base_delta_e_m"], 3) if first_base else "",
            "base_delta_n_m": fmt_csv(first_base["base_delta_n_m"], 3) if first_base else "",
            "base_delta_u_m": fmt_csv(first_base["base_delta_u_m"], 3) if first_base else "",
            "base_azimuth_deg": fmt_csv(first_base["base_azimuth_deg"], 2) if first_base else "",
            "base_elevation_deg": fmt_csv(first_base["base_elevation_deg"], 2) if first_base else "",
            "base_corr_age_s": fmt_csv(first_base["base_corr_age_s"], 2) if first_base else "",
        }

        rows.append(row)

    return rows


def write_metadata_block(out, source_path, epochs, counts):
    keys = sorted(epochs.keys())
    export_time = datetime.now(timezone.utc)

    out.write("# metadata_version,1\n")
    out.write(f"# source_file,{Path(source_path).name}\n")
    out.write(f"# export_generated_utc,{export_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    out.write("# field_separator,comma\n")
    out.write("# datetime_timezone,UTC\n")
    out.write("# datetime_format,YYYY-MM-DD HH:MM:SS\n")
    out.write("# coordinates,latitude/longitude in decimal degrees\n")
    out.write("# heights,height_ellipsoid_m is ellipsoidal ; height_msl_approx_m = ellipsoidal height - geoid undulation\n")
    out.write("# note,PosLocal fields intentionally omitted from CSV because they are often unusable without a valid local datum transformation\n")

    out.write(f"# blocks_pvtgeodetic,{counts.get(BLOCK_PVTGEODETIC, 0)}\n")
    out.write(f"# blocks_poscovgeodetic,{counts.get(BLOCK_POSCOVGEODETIC, 0)}\n")
    out.write(f"# blocks_velcovgeodetic,{counts.get(BLOCK_VELCOVGEODETIC, 0)}\n")
    out.write(f"# blocks_basevectorgeod,{counts.get(BLOCK_BASEVECTORGEOD, 0)}\n")
    out.write(f"# blocks_poslocal,{counts.get(BLOCK_POSLOCAL, 0)}\n")

    if keys:
        first = epochs[keys[0]]
        last = epochs[keys[-1]]
        duration_s = (last["tow_ms"] - first["tow_ms"]) / 1000.0
        out.write(f"# epochs,{len(keys)}\n")
        out.write(f"# start_utc,{format_datetime_utc(first['utc_dt'])}\n")
        out.write(f"# end_utc,{format_datetime_utc(last['utc_dt'])}\n")
        out.write(f"# duration_s,{duration_s:.1f}\n")

    out.write("\n")


def write_csv(out, rows):
    if not rows:
        return

    fieldnames = [
        "datetime_utc",
        "gps_week",
        "tow_ms",
        "fix_mode",
        "error",
        "time_system",
        "datum",
        "lat_deg",
        "lon_deg",
        "height_ellipsoid_m",
        "height_msl_approx_m",
        "vn_mps",
        "ve_mps",
        "vu_mps",
        "nr_sv",
        "reference_id",
        "mean_corr_age_s",
        "sigma_lat_m",
        "sigma_lon_m",
        "sigma_h_m",
        "sigma_vn_mps",
        "sigma_ve_mps",
        "sigma_vu_mps",
        "base_count",
        "base_reference_id",
        "base_length_m",
        "base_delta_e_m",
        "base_delta_n_m",
        "base_delta_u_m",
        "base_azimuth_deg",
        "base_elevation_deg",
        "base_corr_age_s",
    ]

    writer = csv.DictWriter(
        out,
        fieldnames=fieldnames,
        delimiter=",",
        lineterminator="\n",
        extrasaction="ignore",
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(row)


def main():
    parser = argparse.ArgumentParser(description="Export Septentrio PVT SBF blocks to technician-friendly CSV")
    parser.add_argument("path", help="Path to the input .sbf file")
    parser.add_argument(
        "--no-metadata",
        action="store_true",
        help="Write only the CSV table, without the commented metadata block at the top"
    )
    args = parser.parse_args()

    epochs, counts = parse_sbf_file(args.path)
    rows = build_csv_rows(epochs)

    if not args.no_metadata:
        write_metadata_block(sys.stdout, args.path, epochs, counts)

    write_csv(sys.stdout, rows)


if __name__ == "__main__":
    main()
