"""Consolidate pinned raw-hour archives without certifying the candidate calendar.

Only unmodified .bi5 originals and matching receipts count. Existing verified
hours are never redownloaded. Missing scheduled hours remain missing even if
a provider returns an error or the session is presumed closed.
"""
from __future__ import annotations
import argparse
import json
import re
import zipfile
from collections import Counter
from pathlib import Path
from raw90_repair import sha, decode, atomic, source_hour_url
from raw90_resume_inventory import inventory

SOURCES = (
    ("diagnostic", "diagnostic.zip", "4a5afdc200be45aa43dcc8b1e5394476e286a8562e9e67727d7677e1073c6d0c"),
)


def _verify_archive(path, pin):
    if not isinstance(pin,str) or re.fullmatch(r"[0-9a-f]{64}",pin) is None:
        raise ValueError("independent_overlay_pin_required:" + Path(path).name)
    data = Path(path).read_bytes()
    if sha(data) != pin:
        raise ValueError("archive_sha256_mismatch:" + Path(path).name)
    return zipfile.ZipFile(path)


def _key(x):
    return str(x["day"]), int(x["hour"])


def _row(raw, row, source):
    actual = {"url": source_hour_url(row["day"],row["hour"]), "sha256": sha(raw), "ticks": sum(1 for _ in decode(raw))}
    for field, value in actual.items():
        if row.get(field) != value:
            raise ValueError("hour_receipt_mismatch:" + source + ":" + field)
    return actual


def consolidate(zip_root, calendar_root, overlays, restore, report, expected_overlay_pins=None):
    # Validate every overlay pin before modifying the restored checkpoint.
    labels=[label for label,_ in overlays]
    if len(set(labels))!=len(labels) or set(labels)!=set(expected_overlay_pins or {}):
        raise ValueError("independent_overlay_pin_inventory_required")
    for label, archive in overlays:
        with _verify_archive(archive,expected_overlay_pins[label]):
            pass
    restore = Path(restore)
    inv = inventory(zip_root, calendar_root, restore=restore)
    verified = {_key(x): {"url": x["url"], "sha256": x["sha256"], "ticks": x["ticks"], "source": "candidate"} for x in inv["verified"]}
    expected = verified.keys() | {_key(x) for x in inv["missing"]}
    if len(expected) != inv["expected_hours"]:
        raise ValueError("baseline_partition_mismatch")
    attempts = {}
    new_ticks = 0
    new_hours = 0
    for label, archive in overlays:
        pin = (expected_overlay_pins or {}).get(label)
        with _verify_archive(archive, pin) as z:
            data = json.loads(z.read("diagnostic.json"))
            if data.get("scope") not in ("DIAGNOSTIC_ONLY", None):
                raise ValueError("overlay_scope_invalid")
            rows = data.get("results", [])
            if not isinstance(rows, list):
                raise ValueError("overlay_rows_invalid")
            if data.get("attempted") != len(rows):
                raise ValueError("overlay_attempted_count_mismatch")
            for x in rows:
                key = _key(x)
                if key not in expected:
                    raise ValueError("overlay_outside_candidate_calendar:" + str(key))
                if key in attempts:
                    raise ValueError("duplicate_attempt_across_overlays:" + str(key))
                attempts[key] = {"status": x["status"], "source": label, "error": x.get("error")}
                if x["status"] != "RECOVERED":
                    if x["status"] != "FAILED":
                        raise ValueError("unexpected_overlay_status")
                    continue
                basename = f"hourly/{key[0]}/{key[1]:02d}"
                raw = z.read(basename + ".bi5")
                recorded = json.loads(z.read(basename + ".json"))
                receipt = _row(raw, x, label)
                if recorded != receipt:
                    raise ValueError("overlay_receipt_file_mismatch")
                if key in verified:
                    if verified[key]["sha256"] != receipt["sha256"]:
                        raise ValueError("conflicting_raw_source_hour:" + str(key))
                    continue
                out = restore / (basename + ".bi5")
                existing = out.read_bytes() if out.exists() else None
                if existing is not None and existing != raw:
                    raise ValueError("restored_hour_conflict:" + str(key))
                if existing is None:
                    atomic(out, raw)
                atomic(out.with_suffix(".json"), json.dumps(receipt, sort_keys=True).encode())
                verified[key] = {**receipt, "source": label}
                new_ticks += receipt["ticks"]
                new_hours += 1
    missing = sorted(expected - verified.keys())
    by_day = Counter(d for d, h in expected)
    done_by_day = Counter(d for d, h in verified)
    full_days = sorted(d for d, n in by_day.items() if done_by_day[d] == n and n > 0)
    verified_ticks = sum(x["ticks"] for x in verified.values())
    result = {
        "schema": "quantis-raw90-candidate-aggregate/1",
        "status": "CANDIDATE_ONLY_NOT_MARKET_CALENDAR_CERTIFIED",
        "certified": False,
        "production_fidelity_approved": False,
        "baseline_source_run": inv["source_run"],
        "expected_candidate_hours": len(expected),
        "verified_hours": len(verified),
        "missing_hours": len(missing),
        "verified_ticks": verified_ticks,
        "newly_recovered_hours": new_hours,
        "newly_recovered_ticks": new_ticks,
        "candidate_complete_utc_days": len(full_days),
        "candidate_complete_days": full_days,
        "overlays": [name for name, _ in overlays],
        "missing": [{"day": d, "hour": h} for d, h in missing],
        "unresolved_calendar": True,
        "raw_hour_receipt_count": len(verified),
        "source_conflicts": 0,
    }
    atomic(Path(report), (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    atomic(Path(report).with_name("verified_hour_receipts.json"),
           (json.dumps({"verified": [{"day": k[0], "hour": k[1], **v} for k, v in sorted(verified.items())]}, indent=2) + "\n").encode())
    print("RAW90_CONSOLIDATION " + json.dumps({k: v for k, v in result.items() if k not in ("missing", "candidate_complete_days")}), flush=True)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zips", default="zips")
    ap.add_argument("--calendars", default="calendars")
    ap.add_argument("--restore", default="restored_raw")
    ap.add_argument("--report", default="consolidation/aggregate.json")
    ap.add_argument("--diagnostic", default="diagnostic.zip")
    ap.add_argument("--batch", default="batch.zip")
    ap.add_argument("--diagnostic-sha256", default=SOURCES[0][2])
    ap.add_argument("--batch-sha256", required=True)
    args = ap.parse_args()
    overlays = [("diagnostic", args.diagnostic), ("batch", args.batch)]
    pins = {"diagnostic": args.diagnostic_sha256}
    if args.batch_sha256:
        pins["batch"] = args.batch_sha256
    consolidate(args.zips, args.calendars, overlays, args.restore, args.report, pins)


if __name__ == "__main__":
    main()
