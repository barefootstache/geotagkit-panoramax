# report.py
import csv
import json
from pathlib import Path

from .exif import Photo
from .match import Match, Status

COLS = ["path", "status", "utc", "lat", "lon", "bearing", "gap_s", "step_m", "note"]


def write_csv(matches: list[Match], dest: str) -> None:
    with open(dest, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLS)
        for m in matches:
            w.writerow(
                [
                    str(m.photo.path),
                    m.status.value,
                    f"{m.photo.utc:.3f}" if m.photo.utc else "",
                    f"{m.lat:.7f}" if m.lat is not None else "",
                    f"{m.lon:.7f}" if m.lon is not None else "",
                    f"{m.bearing:.1f}" if m.bearing is not None else "",
                    f"{m.gap_s:.1f}" if m.gap_s is not None else "",
                    f"{m.step_m:.2f}" if m.step_m is not None else "",
                    m.photo.note,
                ]
            )


def read_csv_matches(src: str, ok_only: bool = True) -> list[Match]:
    """Re-hydrate rows from a matches.csv produced by `scan`."""
    out: list[Match] = []
    with open(src, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            status = Status(row["status"])
            if ok_only and status is not Status.OK:
                continue
            utc = float(row["utc"]) if row.get("utc") else None
            out.append(
                Match(
                    photo=Photo(path=Path(row["path"]), sha="", utc=utc),
                    status=status,
                    lat=float(row["lat"]) if row.get("lat") else None,
                    lon=float(row["lon"]) if row.get("lon") else None,
                    bearing=float(row["bearing"]) if row.get("bearing") else None,
                    gap_s=float(row["gap_s"]) if row.get("gap_s") else None,
                    step_m=float(row["step_m"]) if row.get("step_m") else None,
                )
            )
    return out


def write_geojson(matches: list[Match], dest: str) -> None:
    feats = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [m.lon, m.lat]},
            "properties": {
                "path": str(m.photo.path),
                "status": m.status.value,
                "bearing": m.bearing,
            },
        }
        for m in matches
        if m.lat is not None
    ]
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh)
