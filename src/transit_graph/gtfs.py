"""Read a GTFS static feed (zip or directory), keeping only the trips of one service date."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import IO

import pandas as pd

# GTFS route types, basic and extended, as used in the VBB feed.
ROUTE_TYPES = {
    "sbahn": {109},
    "ubahn": {400, 1},
    "tram": {900, 0},
    "regional": {100, 106, 2},
    "bus": {700, 3},
    "ferry": {1000, 4},
}

WEEKDAY_COLUMNS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# stop_times.txt of the VBB feed is 400 MB, so it is filtered chunk by chunk.
STOP_TIMES_CHUNK_ROWS = 500_000


@dataclass(frozen=True)
class Feed:
    """The filtered tables of one feed for one service date."""

    stops: pd.DataFrame  # stop_id, stop_name, stop_lat, stop_lon, parent_station
    trips: pd.DataFrame  # trip_id, route_id, line
    stop_times: pd.DataFrame  # trip_id, stop_id, stop_sequence, departure_s
    service_date: date


def _open_table(feed_path: Path, name: str) -> IO[bytes]:
    if feed_path.is_dir():
        return open(feed_path / name, "rb")
    return zipfile.ZipFile(feed_path).open(name)


def _read_table(feed_path: Path, name: str, **read_csv_kwargs) -> pd.DataFrame:
    with _open_table(feed_path, name) as handle:
        return pd.read_csv(handle, **read_csv_kwargs)


def _has_table(feed_path: Path, name: str) -> bool:
    if feed_path.is_dir():
        return (feed_path / name).exists()
    with zipfile.ZipFile(feed_path) as archive:
        return name in archive.namelist()


def parse_gtfs_time(value: str) -> int:
    """Convert "HH:MM:SS" to seconds after midnight; GTFS hours reach 24 and above past midnight."""
    hours, minutes, seconds = value.strip().split(":")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds)


def feed_date_range(feed_path: str | Path) -> tuple[date, date]:
    """First and last date covered by calendar.txt."""
    calendar = _read_table(Path(feed_path), "calendar.txt", dtype=str)
    first, last = calendar["start_date"].min(), calendar["end_date"].max()
    return datetime.strptime(first, "%Y%m%d").date(), datetime.strptime(last, "%Y%m%d").date()


def active_service_ids(feed_path: str | Path, service_date: date) -> set[str]:
    """Service ids that run on `service_date`, after the calendar_dates.txt exceptions."""
    feed_path = Path(feed_path)
    day = service_date.strftime("%Y%m%d")
    active: set[str] = set()

    if _has_table(feed_path, "calendar.txt"):
        calendar = _read_table(feed_path, "calendar.txt", dtype=str)
        weekday = WEEKDAY_COLUMNS[service_date.weekday()]
        runs = (
            (calendar[weekday] == "1")
            & (calendar["start_date"] <= day)
            & (calendar["end_date"] >= day)
        )
        active = set(calendar.loc[runs, "service_id"])

    if _has_table(feed_path, "calendar_dates.txt"):
        exceptions = _read_table(feed_path, "calendar_dates.txt", dtype=str)
        today = exceptions[exceptions["date"] == day]
        active |= set(today.loc[today["exception_type"] == "1", "service_id"])
        active -= set(today.loc[today["exception_type"] == "2", "service_id"])

    return active


def load_feed(
    feed_path: str | Path,
    service_date: date,
    route_types: set[int],
    agency_names: list[str] | None = None,
) -> Feed:
    """Load the trips of the given route types and agencies that run on `service_date`."""
    feed_path = Path(feed_path)

    routes = _read_table(feed_path, "routes.txt", dtype=str)
    routes = routes[routes["route_type"].astype(int).isin(route_types)]
    # Line names are not unique in the VBB feed: DB Regio also runs an "S1" outside Berlin.
    if agency_names:
        agency = _read_table(feed_path, "agency.txt", dtype=str)
        pattern = "|".join(re.escape(name) for name in agency_names)
        matches = agency["agency_name"].str.contains(pattern, case=False, regex=True)
        wanted = agency.loc[matches, "agency_id"]
        routes = routes[routes["agency_id"].isin(wanted)]

    services = active_service_ids(feed_path, service_date)
    trips = _read_table(feed_path, "trips.txt", dtype=str, usecols=["route_id", "service_id", "trip_id"])
    trips = trips[trips["service_id"].isin(services)]
    trips = trips.merge(routes[["route_id", "route_short_name"]], on="route_id")
    trips = trips.rename(columns={"route_short_name": "line"})[["trip_id", "route_id", "line"]]

    stop_times = _read_stop_times(feed_path, set(trips["trip_id"]))

    stops = _read_table(
        feed_path,
        "stops.txt",
        dtype=str,
        usecols=["stop_id", "stop_name", "stop_lat", "stop_lon", "parent_station"],
    )
    stops[["stop_lat", "stop_lon"]] = stops[["stop_lat", "stop_lon"]].astype(float)

    return Feed(stops=stops, trips=trips.reset_index(drop=True), stop_times=stop_times, service_date=service_date)


def _read_stop_times(feed_path: Path, trip_ids: set[str]) -> pd.DataFrame:
    with _open_table(feed_path, "stop_times.txt") as handle:
        chunks = pd.read_csv(
            handle,
            dtype=str,
            usecols=["trip_id", "stop_id", "stop_sequence", "departure_time"],
            chunksize=STOP_TIMES_CHUNK_ROWS,
        )
        kept = [chunk[chunk["trip_id"].isin(trip_ids)] for chunk in chunks]
    stop_times = pd.concat(kept, ignore_index=True)
    stop_times["stop_sequence"] = stop_times["stop_sequence"].astype(int)
    stop_times["departure_s"] = stop_times["departure_time"].map(parse_gtfs_time)
    return stop_times.drop(columns="departure_time")
