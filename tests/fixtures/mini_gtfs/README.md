# Synthetic test feed

Hand-written GTFS feed for the unit tests. It does not describe a real network.

```
          E
          |  L2 (180 s per hop)
A -- B -- C -- D     L1 (120 s per hop)
     |    |    |
     |    F    |
     +--- G ---+     L3 (200 s per hop)
```

The test date is Wednesday 2027-01-06. Trips that must not end up in the graph:

| Trip | Why it is excluded |
|---|---|
| T6 (A to D direct) | weekend-only service |
| T7 (A to C direct) | service removed on the test date by calendar_dates.txt |
| T8 (A to F) | bus route |
| T9 (E to A) | a second agency that also has a line called L1 |

L3 runs on service X, which only exists through a calendar_dates.txt addition.
Stop G has no parent station.
