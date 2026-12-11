# report.py
import csv
import json
from .match import Match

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
