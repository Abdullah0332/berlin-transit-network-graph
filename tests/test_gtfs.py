import shutil
from datetime import date

import pytest

from conftest import RAIL, TEST_DATE
from transit_graph import gtfs


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("00:00:00", 0), ("08:02:30", 28950), ("24:03:00", 86580), (" 5:00:00", 18000)],
)
def test_parse_gtfs_time_handles_hours_past_midnight(text, seconds):
    assert gtfs.parse_gtfs_time(text) == seconds


def test_feed_date_range(feed_dir):
    assert gtfs.feed_date_range(feed_dir) == (date(2027, 1, 4), date(2027, 12, 31))


def test_active_services_apply_calendar_dates_exceptions(feed_dir):
    # WKR is a weekday service removed on this date; X exists only as an addition.
    assert gtfs.active_service_ids(feed_dir, TEST_DATE) == {"WK", "X"}


def test_active_services_on_a_normal_weekday_and_weekend(feed_dir):
    assert gtfs.active_service_ids(feed_dir, date(2027, 1, 7)) == {"WK", "WKR"}
    assert gtfs.active_service_ids(feed_dir, date(2027, 1, 9)) == {"WE"}


def test_no_service_outside_the_calendar_period(feed_dir):
    assert gtfs.active_service_ids(feed_dir, date(2026, 12, 30)) == set()


def test_load_feed_filters_by_date_route_type_and_agency(feed):
    assert sorted(feed.trips["trip_id"]) == ["T1", "T2", "T3", "T4", "T5"]
    assert set(feed.stop_times["trip_id"]) == set(feed.trips["trip_id"])


def test_load_feed_without_agency_filter_keeps_the_second_agency(feed_dir):
    feed = gtfs.load_feed(feed_dir, TEST_DATE, RAIL)
    assert "T9" in set(feed.trips["trip_id"])


def test_zip_feed_gives_the_same_tables_as_a_directory(feed, feed_dir, tmp_path):
    archive = shutil.make_archive(str(tmp_path / "feed"), "zip", feed_dir)
    zipped = gtfs.load_feed(archive, TEST_DATE, RAIL, ["Test Rail"])
    assert zipped.trips.equals(feed.trips)
    assert zipped.stop_times.equals(feed.stop_times)


def test_stop_times_are_filtered_across_chunk_boundaries(feed, feed_dir, monkeypatch):
    monkeypatch.setattr(gtfs, "STOP_TIMES_CHUNK_ROWS", 4)
    chunked = gtfs.load_feed(feed_dir, TEST_DATE, RAIL, ["Test Rail"])
    assert chunked.stop_times.equals(feed.stop_times)
