# cli.py
from __future__ import annotations

import argparse
import calendar
import shutil
import sys
from collections import Counter
from pathlib import Path

from .exif import iter_images, read_batch, write_tags
from .gpx import load_track
from .match import match_all
from .report import read_csv_matches, write_csv, write_geojson


def infer_offset(photos, track, span=14 * 3600, coarse=900) -> int:
    """Pick the UTC offset (seconds) that puts the most photos inside the track."""
    naive = [p.utc for p in photos if p.utc is not None]
    best, best_hits = 0, -1
    for off in range(-span, span + 1, coarse):
        hits = sum(1 for t in naive if track.in_range(t + off))
        if hits > best_hits:
            best, best_hits = off, hits
    for off in range(best - coarse, best + coarse + 1, 60):
        hits = sum(1 for t in naive if track.in_range(t + off))
        if hits > best_hits:
            best, best_hits = off, hits
    return best


def sync_matches(a) -> int:
    if not a.matches.is_file():
        print(f"no matches file: {a.matches}", file=sys.stderr)
        return 1

    matches = read_csv_matches(str(a.matches))
    if not matches:
        print("no OK rows in matches file", file=sys.stderr)
        return 1

    a.dest.mkdir(parents=True, exist_ok=True)
    written, failed = 0, 0
    for m in matches:
        src = m.photo.path
        if not src.is_file():
            print(f"missing: {src}", file=sys.stderr)
            failed += 1
            continue
        if m.lat is None or m.lon is None:
            print(f"no coordinates: {src}", file=sys.stderr)
            failed += 1
            continue
        dest = a.dest / f"{src.stem}_ready{src.suffix}"
        shutil.copy2(src, dest)
        offset_min = 0
        if m.photo.utc is not None:
            offset_min = round(src.stat().st_mtime - m.photo.utc) // 60
        try:
            write_tags(
                dest,
                m.lat,
                m.lon,
                m.bearing,
                m.photo.utc,
                offset_min,
                a.exiftool,
            )
        except RuntimeError as exc:
            print(exc, file=sys.stderr)
            failed += 1
            continue
        written += 1

    print(f"written: {written} -> {a.dest}", file=sys.stderr)
    if failed:
        print(f"failed: {failed}", file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="geotagkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    scan = sub.add_parser("scan", help="dry run: build a match table, write nothing")
    scan.add_argument("images", type=Path)
    scan.add_argument("gpx", type=Path)
    scan.add_argument("-o", "--out", default="matches.csv")
    scan.add_argument("--geojson")
    scan.add_argument("--max-interp", type=float, default=300.0)
    scan.add_argument("--max-extrap", type=float, default=0.0)
    scan.add_argument("--tz-offset", help="override, e.g. +02:00")
    scan.add_argument("--keep-existing", action="store_true")
    scan.add_argument("--exiftool", default="exiftool")

    sync = sub.add_parser("sync", help="copy OK matches to a photos dir and write EXIF")
    sync.add_argument("matches", type=Path, help="matches.csv from `scan`")
    sync.add_argument(
        "dest",
        type=Path,
        nargs="?",
        default=Path("photos"),
        help="output directory (default: ./photos)",
    )
    sync.add_argument("--exiftool", default="exiftool")

    a = ap.parse_args(argv)
    if a.cmd == "sync":
        return sync_matches(a)
    if a.cmd != "scan":
        return 1

    track = load_track(str(a.gpx))
    paths = list(iter_images(a.images))
    if not paths:
        print("no images found", file=sys.stderr)
        return 1

    photos = read_batch(paths, a.exiftool)

    seen, uniq = set(), []
    for p in photos:
        if p.sha not in seen:
            seen.add(p.sha)
            uniq.append(p)

    if a.tz_offset:
        sign = -1 if a.tz_offset.startswith("-") else 1
        hh, mm = a.tz_offset.lstrip("+-").split(":")[:2]
        off = sign * (int(hh) * 3600 + int(mm) * 60)
        for p in uniq:
            if p.ambiguous and p.utc is not None:
                p.utc -= off
                p.ambiguous = False
    else:
        off = infer_offset([p for p in uniq if p.ambiguous], track)
        for p in uniq:
            if p.ambiguous and p.utc is not None:
                p.utc -= off
                p.ambiguous = False
        print(f"inferred UTC offset: {off:+d}s", file=sys.stderr)

    matches = match_all(uniq, track, a.max_interp, a.max_extrap)
    write_csv(matches, a.out)
    if a.geojson:
        write_geojson(matches, a.geojson)

    for status, n in Counter(m.status.value for m in matches).most_common():
        print(f"{status:20s} {n}", file=sys.stderr)
    print(f"duplicates dropped: {len(photos) - len(uniq)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
