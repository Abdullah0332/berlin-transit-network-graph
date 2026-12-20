# berlin-transit-network-graph

Builds a graph of the Berlin S-Bahn and U-Bahn network from the public VBB GTFS timetable feed and analyses it with pandas and networkx. It exists to show which stations the network depends on: a timetable feed gives a real travel time for every segment, so every edge has a measured travel time as its weight.

The tool answers three questions:

1. Which stations are the most central (degree, betweenness, mean travel time to all other stations)?
2. Which stations hurt the most when they close? For every station it counts the station pairs that lose their connection and the pairs that still connect but take longer.
3. What is the fastest route between two stations, with a time cost for each change of line?

## How it works

```text
GTFS zip --build--> stations.csv + edges.csv --analyze--> results/*.csv, map
                                             --route----> fastest route on stdout
```

### Reading the feed (`gtfs.py`)

The VBB zip is 80 MB and unpacks to 625 MB; `stop_times.txt` alone is 404 MB. The loader first picks the trips it needs (route type, agency, services that run on one date according to `calendar.txt` and `calendar_dates.txt`) and then streams `stop_times.txt` in chunks, keeping only the rows of those trips. The agency filter is needed because line names are not unique in the feed.

### Building the network (`network.py`)

Platforms are merged into their parent station. Each pair of consecutive stops of a trip becomes a segment `(station, station, line)`. The travel time of a segment is the median over all trips of the day, measured departure to departure. Segments used by fewer than 10 trips on the day are dropped, which removes depot runs and one-off diversions. The result is two CSV files, small enough to commit (`data/processed/`).

Two graphs are built from those files:

- The station graph has one node per station and one edge per directly connected pair. It is used for centrality and articulation points. Changing lines is free on this graph.
- The line graph adds one node per (station, line). Riding a line moves between nodes of that line, and changing lines goes through the station node and costs a fixed penalty (5 minutes by default). It is used for routing and closure impact.

### Analysis (`analysis.py`)

- Betweenness is weighted by travel time and normalised to 0..1.
- `closeness_min` is the mean travel time in minutes from a station to every other station. Lower is more central.
- Articulation stations are the stations whose removal splits the station graph. `cut_off` is the number of stations left outside the largest remaining part.
- Closure impact removes one station at a time from the line graph, together with its platform nodes, so trains cannot pass through it either. All station-to-station times are recomputed with scipy's Dijkstra and compared with the baseline. A "trip" is an unordered pair of the remaining stations. Every pair counts once because GTFS has no passenger numbers.

### Routing (`routing.py`)

Dijkstra on the line graph, then the path is cut into legs, one per line.

## How to run

Python 3.10 or newer. Everything below was run on Python 3.13.

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

The repository includes the processed network (`data/processed/`), so `analyze` and `route` work straight away:

```bash
.venv/bin/transit-graph analyze
.venv/bin/transit-graph route "Hönow" "Wannsee"
```

To rebuild the network from the raw feed (80 MB download, no login, not committed):

```bash
.venv/bin/python scripts/download_gtfs.py
.venv/bin/transit-graph info                      # date range the feed covers
.venv/bin/transit-graph build --date 2027-02-10   # must lie inside that range
```

VBB replaces the feed regularly. A feed downloaded later covers other dates and may give other numbers than the ones below.

Options of `build`: `--modes` (sbahn, ubahn, tram, regional, bus, ferry), `--agency` (substring of the agency name; pass it with no value to keep all agencies), `--min-trips`. `analyze` and `route` take `--transfer-penalty` in seconds.

## Tests

```bash
.venv/bin/python -m pytest
```

39 tests, all passing. They run on a hand-written synthetic feed of 7 stations and 3 lines in `tests/fixtures/mini_gtfs/`, which does not describe a real network. It is small enough that every expected travel time, centrality value and closure count in the tests was worked out by hand. The tests need no download. `.github/workflows/tests.yml` runs the same command on every push and pull request.

## Results

These numbers come from the VBB feed with files dated 2026-12-17 (downloaded 2026-12-19), service date Wednesday 2027-02-10, S-Bahn Berlin and BVG U-Bahn only, produced by:

```bash
.venv/bin/transit-graph build --date 2027-02-10
.venv/bin/transit-graph analyze
```

The full tables are in `results/`. The build took about 3 seconds and the analysis about 9 seconds on a laptop.

### Network

7,076 trips and 155,229 stop events on that day give 311 stations, 361 station-to-station edges and 25 lines (S1 to S9 with their variants, U1 to U9). The count includes the S-Bahn stations in Brandenburg, such as Potsdam and Strausberg. The graph is one connected component.

### Betweenness

Top 5 from `results/centrality.csv`:

| Station | Degree | Lines | Betweenness | Mean time to other stations (min) |
|---|---|---|---|---|
| S Südkreuz | 4 | 7 | 0.202 | 19.3 |
| S Ostkreuz | 5 | 8 | 0.200 | 20.5 |
| S+U Wedding | 5 | 4 | 0.192 | 19.1 |
| S+U Lichtenberg | 4 | 4 | 0.192 | 22.4 |
| S+U Neukölln | 5 | 5 | 0.183 | 20.9 |

Betweenness and closeness rank the stations differently. Friedrichstraße has the lowest mean travel time to all other stations (18.5 min) but a betweenness of only 0.101. Alexanderplatz has the most neighbours (7).

![Station graph with marker area by betweenness](results/network_betweenness.png)

### Articulation stations

128 of the 311 stations split the station graph when removed (`results/articulation_stations.csv`). The largest cuts:

| Station | Stations cut off |
|---|---|
| S+U Lichtenberg | 33 |
| S+U Wuhletal | 17 |
| S Baumschulenweg | 15 |
| S Südkreuz | 14 |
| S Schöneweide | 14 |

### Closure impact

With one station closed there are 47,895 pairs of other stations (`results/closure_impact.csv`). Closing a station disconnects at least one pair for 128 stations and lengthens at least one trip for 179.

Most disconnected pairs:

| Closed station | Disconnected pairs | Delayed pairs | Mean delay (min) | Total delay (h) |
|---|---|---|---|---|
| S+U Lichtenberg | 9,141 | 58 | 6.2 | 6.0 |
| S+U Wuhletal | 5,047 | 4 | 4.8 | 0.3 |
| S Baumschulenweg | 4,425 | 125 | 1.2 | 2.4 |
| S Schöneweide | 4,168 | 0 | 0.0 | 0.0 |
| S Südkreuz | 4,144 | 4,187 | 6.7 | 468.0 |

Most added travel time, summed over all delayed pairs:

| Closed station | Disconnected pairs | Delayed pairs | Mean delay (min) | Total delay (h) |
|---|---|---|---|---|
| S+U Pankow | 0 | 3,372 | 31.9 | 1,795.2 |
| S Pankow-Heinersdorf | 0 | 3,054 | 31.3 | 1,591.4 |
| S+U Gesundbrunnen | 0 | 9,493 | 9.1 | 1,436.7 |
| S Ostkreuz | 3,000 | 9,347 | 7.8 | 1,207.4 |
| S Treptower Park | 0 | 6,857 | 9.5 | 1,087.2 |

The two rankings name different stations. Lichtenberg is the only way into the eastern branches (S5, S7, S75 and the U5), so closing it isolates 33 stations but delays almost nobody else. Pankow isolates nobody, because the stations north of it can still be reached the long way round (S1 to Hohen Neuendorf, then S8 back south), but that detour adds about half an hour to more than 3,000 station pairs. Gesundbrunnen and Ostkreuz delay the most pairs, by 9.1 and 7.8 minutes on average.

### Routing

Two example runs:

```text
$ transit-graph route "Alexanderplatz" "Zoologischer Garten"
S+U Alexanderplatz Bhf (Berlin) -> S+U Zoologischer Garten Bhf (Berlin)
  S3   S+U Alexanderplatz Bhf (Berlin) -> S+U Zoologischer Garten Bhf (Berlin)  (6 stops, 13.3 min)
ride 13.3 min + 0 transfer(s) x 5 min = 13.3 min

$ transit-graph route "Hönow" "Wannsee"
U Hönow (Berlin) -> S Wannsee Bhf (Berlin)
  U5   U Hönow (Berlin) -> S+U Alexanderplatz Bhf (Berlin)  (19 stops, 32.8 min)
  S7   S+U Alexanderplatz Bhf (Berlin) -> S Wannsee Bhf (Berlin)  (12 stops, 32.1 min)
ride 64.9 min + 1 transfer(s) x 5 min = 69.9 min
```

Where several lines share a track and take the same time, the leg names one of them.

## Not run yet

- Tram, bus, regional rail and ferry. The `--modes` option accepts them and the loader has their route types, but only the S-Bahn and U-Bahn network was built and checked. To run: `transit-graph build --date 2027-02-10 --modes sbahn ubahn tram --agency`. Expect several thousand stations with bus included, and a much slower `analyze`, because closure impact runs one all-pairs Dijkstra per station.
- Other service dates. Only one Wednesday was built. A Saturday or a night network needs another `build --date`.
- The download script against the live server. The feed in `data/raw/` was fetched once on 2026-12-19 and not downloaded a second time. The URL in `scripts/download_gtfs.py` was checked and still redirects to a zip of the same size (80,044,679 bytes).
- Python 3.10 to 3.12. `pyproject.toml` allows them, but the tests ran on 3.13 only.
- The GitHub Actions workflow. It is written but has not run, because the repository has not been pushed.

## Limitations

- Every station pair counts the same. Closing a station in the centre affects far more passengers than the pair counts suggest, and a station at the end of a branch far fewer. GTFS has no demand data.
- There are no timetables in the graph. Travel time is the median ride time per segment and waiting time is ignored, so a line that runs every 20 minutes looks as good as one that runs every 3. The transfer penalty is the same 5 minutes at every station.
- Walking transfers are missing. Stations are only joined where the feed gives them a common parent station. Two stations a short walk apart (the feed's `transfers.txt` and `pathways.txt` are not read) count as unconnected.
- Closure means the whole station closes for all lines and trains do not pass through. A real closure usually affects one line or one platform.
- The network is S-Bahn and U-Bahn only. The 128 articulation stations and the disconnected pairs overstate the real effect, because buses, trams and regional trains serve most of those branches too.
- Centrality on the station graph ignores transfer cost, so it is not consistent with the routing and closure numbers, which include it.
- The graph is undirected. The Ringbahn lines S41 and S42 run in one direction each and are treated as running both ways.
- The results describe one feed and one service date. Construction diversions in that feed are part of the numbers.

## Next steps

- Weight station pairs with a demand estimate, for example population around each station.
- Add walking transfers from `transfers.txt`.
- Add waiting time from the headway of each line, so that frequency affects routes.
- Build the network with tram and bus and compare how many articulation stations remain.

## Data source and licence

Timetable data: VBB Verkehrsverbund Berlin-Brandenburg GmbH, GTFS static feed, https://www.vbb.de/vbbgtfs, licensed under CC BY 4.0. `data/processed/` and `results/` are derived from it.

Code: MIT, see `LICENSE`.
