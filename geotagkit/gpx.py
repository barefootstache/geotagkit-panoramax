from __future__ import annotations

import bisect
import calendar
import math
from dataclasses import dataclass, field
from datetime import datetime

import gpxpy

EARTH_R = 6371008.8
IMAGE_EXT = {
    ".jpg",
    ".jpeg",
    ".png",
    ".heic",
    ".heif",
    ".dng",
    ".tif",
    ".tiff",
    ".webp",
}


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(min(1.0, math.sqrt(a)))


def initial_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


@dataclass(frozen=True, slots=True)
class TrackPoint:
    t: float  # epoch seconds, UTC
    lat: float
    lon: float


@dataclass
class Track:
    points: list[TrackPoint] = field(default_factory=list)
    breaks: set[int] = field(default_factory=set)  # indices starting a new segment
    _times: list[float] = field(default_factory=list)

    @property
    def t_start(self) -> float:
        return self._times[0]

    @property
    def t_end(self) -> float:
        return self._times[-1]

    def in_range(self, t: float) -> bool:
        return self.t_start <= t <= self.t_end

    def bracket(self, t: float) -> tuple[int, int] | None:
        """Index pair surrounding t, or None if t is off either end."""
        i = bisect.bisect_left(self._times, t)
        if i == 0 or i >= len(self._times):
            return None
        return i - 1, i

    def is_segment_break(self, i: int) -> bool:
        return i in self.breaks


def load_track(path: str) -> Track:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        gpx = gpxpy.parse(fh)

    track = Track()
    for seg in gpx.tracks:
        for s in seg.segments:
            first = True
            for p in s.points:
                if p.time is None:
                    continue
                if first and track.points:
                    track.breaks.add(len(track.points))
                first = False
                track.points.append(
                    TrackPoint(
                        t=calendar.timegm(p.time.utctimetuple())
                        + p.time.microsecond / 1e6,
                        lat=p.latitude,
                        lon=p.longitude,
                    )
                )

    track.points.sort(key=lambda p: p.t)
    track._times = [p.t for p in track.points]
    if not track.points:
        raise ValueError(f"no timestamped points in {path}")
    return track
