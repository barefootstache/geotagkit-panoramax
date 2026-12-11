from __future__ import annotations

import calendar
import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .gpx import IMAGE_EXT

TAGS = [
    "-DateTimeOriginal",
    "-SubSecTimeOriginal",
    "-OffsetTimeOriginal",
    "-GPSLatitude",
    "-GPSLongitude",
    "-GPSImgDirection",
]


@dataclass(slots=True)
class Photo:
    path: Path
    sha: str
    utc: float | None = None
    offset_min: int | None = None
    ambiguous: bool = False
    lat: float | None = None
    lon: float | None = None
    bearing: float | None = None
    note: str = ""


def iter_images(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMAGE_EXT:
            yield p


def digest(p: Path) -> str:
    h = hashlib.blake2b(digest_size=16)
    with open(p, "rb") as fh:
        h.update(fh.read(65536))
    h.update(str(p.stat().st_size).encode())
    return h.hexdigest()


def _parse_offset(raw: str | None) -> int | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        sign = -1 if raw[0] == "-" else 1
        hh, mm = raw.lstrip("+-").split(":")[:2]
        return sign * (int(hh) * 60 + int(mm))
    except (ValueError, IndexError):
        return None


def read_batch(paths: list[Path], exiftool: str = "exiftool") -> list[Photo]:
    cmd = [exiftool, "-json", "-n", "-q", "-q", *TAGS, "--", *map(str, paths)]
    out = subprocess.run(cmd, capture_output=True, text=True, check=False)
    rows = json.loads(out.stdout or "[]")

    photos: list[Photo] = []
    for row in rows:
        p = Path(row["SourceFile"])
        photo = Photo(path=p, sha=digest(p))

        if row.get("GPSLatitude") is not None and row.get("GPSLongitude") is not None:
            photo.lat, photo.lon = row["GPSLatitude"], row["GPSLongitude"]
            photo.note = "already geotagged"

        raw = row.get("DateTimeOriginal")
        if not raw:
            photo.note = photo.note or "no capture time"
            photos.append(photo)
            continue

        try:
            naive = datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
        except ValueError:
            photo.note = "unparseable capture time"
            photos.append(photo)
            continue

        sub = row.get("SubSecTimeOriginal")
        if isinstance(sub, (int, float)):
            frac = float(sub) / 10 ** len(str(int(sub)))
        elif sub and str(sub).isdigit():
            frac = float(f"0.{sub}")
        else:
            frac = 0.0
        epoch = calendar.timegm(naive.timetuple()) + frac

        photo.offset_min = _parse_offset(row.get("OffsetTimeOriginal"))
        if photo.offset_min is not None:
            photo.utc = epoch - photo.offset_min * 60
        else:
            photo.utc = epoch
            photo.ambiguous = True

        if row.get("GPSImgDirection") is not None:
            photo.bearing = row["GPSImgDirection"]
        photos.append(photo)

    return photos
