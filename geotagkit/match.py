from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .exif import Photo
from .gpx import Track, haversine, initial_bearing


class Status(str, Enum):
    OK = "OK"
    EXTRAPOLATED = "EXTRAPOLATED"
    SEGMENT_GAP = "SEGMENT_GAP"
    BEFORE_TRACK = "BEFORE_TRACK"
    AFTER_TRACK = "AFTER_TRACK"
    NO_TIME = "NO_TIME"
    TIMEZONE_AMBIGUOUS = "TIMEZONE_AMBIGUOUS"
    ALREADY_GEOTAGGED = "ALREADY_GEOTAGGED"


@dataclass(slots=True)
class Match:
    photo: Photo
    status: Status
    lat: float | None = None
    lon: float | None = None
    bearing: float | None = None
    gap_s: float | None = None
    step_m: float | None = None


def match_one(
    photo: Photo, track: Track, max_interp: float, max_extrap: float
) -> Match:
    if photo.lat is not None:
        return Match(
            photo, Status.ALREADY_GEOTAGGED, photo.lat, photo.lon, photo.bearing
        )
    if photo.utc is None:
        return Match(photo, Status.NO_TIME)
    if photo.ambiguous:
        return Match(photo, Status.TIMEZONE_AMBIGUOUS)

    t = photo.utc
    if not track.in_range(t):
        if t < track.t_start:
            return Match(photo, Status.BEFORE_TRACK, gap_s=track.t_start - t)
        return Match(photo, Status.AFTER_TRACK, gap_s=t - track.t_end)

    pair = track.bracket(t)
    if pair is None:
        return Match(photo, Status.NO_TIME)

    i, j = pair
    p1, p2 = track.points[i], track.points[j]
    span = p2.t - p1.t

    if span > max_interp:
        if span - (t - p1.t) > max_extrap and t - p1.t > max_extrap:
            return Match(photo, Status.EXTRAPOLATED, gap_s=span)
        status = Status.EXTRAPOLATED
    else:
        status = Status.SEGMENT_GAP if track.is_segment_break(j) else Status.OK

    f = 0.5 if span <= 0 else (t - p1.t) / span
    lat = p1.lat + (p2.lat - p1.lat) * f
    lon = p1.lon + (p2.lon - p1.lon) * f

    bearing = None
    if (p1.lat, p1.lon) != (p2.lat, p2.lon):
        bearing = initial_bearing(p1.lat, p1.lon, p2.lat, p2.lon)

    return Match(
        photo,
        status,
        lat,
        lon,
        bearing,
        gap_s=span,
        step_m=haversine(p1.lat, p1.lon, p2.lat, p2.lon),
    )


def match_all(
    photos: list[Photo],
    track: Track,
    max_interp: float = 300.0,
    max_extrap: float = 0.0,
) -> list[Match]:
    return [match_one(p, track, max_interp, max_extrap) for p in photos]
