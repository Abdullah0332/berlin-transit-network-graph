from datetime import date
from pathlib import Path

import pytest

from transit_graph import gtfs, network

FEED_DIR = Path(__file__).parent / "fixtures" / "mini_gtfs"
TEST_DATE = date(2027, 1, 6)  # a Wednesday
RAIL = gtfs.ROUTE_TYPES["sbahn"] | gtfs.ROUTE_TYPES["ubahn"]
PENALTY_S = 300.0


@pytest.fixture(scope="session")
def feed_dir() -> Path:
    return FEED_DIR


@pytest.fixture(scope="session")
def feed() -> gtfs.Feed:
    return gtfs.load_feed(FEED_DIR, TEST_DATE, RAIL, ["Test Rail"])


@pytest.fixture(scope="session")
def net(feed) -> network.Network:
    return network.build_network(feed)


@pytest.fixture(scope="session")
def stations(net):
    return network.station_graph(net)


@pytest.fixture(scope="session")
def lines(net):
    return network.line_graph(net, PENALTY_S)
