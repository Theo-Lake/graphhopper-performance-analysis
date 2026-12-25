# GraphHopper performance analysis

Load testing, regression detection and tracing of the [GraphHopper](https://github.com/graphhopper/graphhopper) routing engine, done as university coursework (Quality of Scalable Software, Lancaster University).

**Main findings**

1. **The server's limit:** the baseline server keeps up with up to 10 iterations/s (30.1 req/s) and breaks at 12 iterations/s. Past that point it never recovers.
2. **A regression in one of three builds:** jar 1 makes car routes about 4 times slower (1.88 ms to 7.83 ms, Welch's t = 96.1, Cohen's d = 43.0). Bike routes, and jars 2 and 3, show no significant change.
3. **Where it comes from:** tracing with Kieker places the slowdown in the Contraction Hierarchies search. The deepest traced method that got slower is `DijkstraBidirectionCH.entryIsStallable`, which went from 0.66 µs to 15.94 µs per call. The suspected cause is the untraced `RoutingCHEdgeIteratorImpl.next()`.

## The story

### 1. How much load can the server take? (`artifact1/`)

A k6 workload sends three requests per iteration between random origin/destination pairs in Saxony, Germany, 50 to 60 km apart: a car route, a bike route, and a bike route through a via point.

With one virtual user for 5 minutes (951 iterations, 2853 requests, no failures), car routes take 1.9 ms on average and bike routes 61.2 ms. Only the car profile uses Contraction Hierarchies (CH), which precomputes shortcuts.

The stress test raises the arrival rate from 2 to 100 iterations/s in steps of 2, holding each level for 20 s. A level counts as stable if the server achieves at least 95% of the offered rate with under 1% errors.

![Stress test: throughput and p95 latency per load level](charts/stress_test.png)

- Up to 10 it/s the server keeps up: 10.1 it/s achieved, 30.1 req/s, mean latency 312 ms.
- Latency rises well before that: p95 goes from 442 ms at 2 it/s to 1526 ms at 10 it/s.
- At 12 it/s it breaks: only 6.9 it/s achieved, p95 6157 ms.
- From 16 it/s, requests start to fail, mostly on k6's 60 s timeout. Throughput never recovers at higher levels.

### 2. Which build has a regression? (`artifact2/`)

Three modified GraphHopper builds were compared with the baseline. Each version ran the same 5-minute load test 10 times, with the versions taking turns so that changes on the machine affect all of them equally. Every run used the same requests in the same order. For each run, the mean latency was taken after a 60 s warmup. Each jar was then compared with the baseline using Welch's t-test (two-sided, alpha = 0.01) and Cohen's d.

![Mean car and bike latency for the baseline and jars 1 to 3](charts/regression.png)

Only jar 1 changed, and only for car routes. Since only the car profile uses CH, the regression is most likely in the CH code.

### 3. Tracing the cause (`artifact3/`)

[Kieker](https://kieker-monitoring.net) times every call to the methods of selected classes. That adds overhead, so the traced classes were chosen step by step on the baseline (mean latency in ms, from `template3.txt`):

| Experiment | Traced classes | Car | Bike |
|---|---|---|---|
| A | `Router` | 1.74 | 62.53 |
| B | A + `ViaRouting`, `PathMerger` | 1.84 | 63.99 |
| C | B + CH search classes + `AbstractBidirAlgo` | 29.78 | 2457.46 |
| D | C + path unpacking | 43.96 | 2402.49 |
| E | D without `AbstractBidirAlgo` | 2.56 | 69.86 |

`AbstractBidirAlgo` is shared with the bike search and caused most of the overhead, so experiment E was used. With it, tracing adds 0.68 ms to car and 2.90 ms to bike latency. The load test was then run 5 times on the baseline and 5 times on jar 1. Each of the 65 traced methods was compared with Welch's t-test on its mean time per call for car requests. 19 methods got significantly slower and 1 got significantly faster.

![Time per call of the traced methods that slowed down most](charts/tracing.png)

A slower method also makes every method that calls it slower. So the deepest slower method, `DijkstraBidirectionCH.entryIsStallable` (0.66 µs to 15.94 µs per call, t = 43.46), is the best lead. `calcWeight`, which it calls, did not get slower.

The `fillEdges` methods also slowed down, although they don't call `entryIsStallable`. What they have in common is iterating over CH edges with storage code that was not traced. Comparing the classes of jar 1 with the baseline pointed to `com.graphhopper.storage.RoutingCHEdgeIteratorImpl` as the only changed class. That makes its `next()` method the **suspected** cause. It was not traced, so Kieker can't confirm it directly.

## Results

| Artifact | Question | Result |
|---|---|---|
| 1. Load and stress | Where does the baseline break? | Stable up to 10 it/s (30.1 req/s); breaks at 12 it/s (p95 6157 ms) |
| 2. Regression | Which jar is slower? | Jar 1, car only: 1.88 → 7.83 ms (t = 96.1, d = 43.0); jars 2 and 3 unchanged |
| 3. Tracing | Where is the slowdown? | `DijkstraBidirectionCH.entryIsStallable`: 0.66 → 15.94 µs per call (t = 43.46); suspected cause `RoutingCHEdgeIteratorImpl.next()` |

**Method**

- **Load generation:** [k6](https://k6.io), with 100 fixed, routable origin/destination pairs. Load tests use 1 virtual user for 5 minutes; the stress test uses k6's ramping-arrival-rate executor.
- **Repetition:** 10 runs per version in Artifact 2 and 5 per version in Artifact 3, with the versions alternating. The first 60 s of each run are removed as warmup.
- **Statistics:** Welch's t-test (two-sided, alpha = 0.01), which does not assume equal variances, plus Cohen's d for effect size.
- **Tracing:** Kieker 2.0.4 (ByteBuddy agent), limited to selected classes to keep the overhead low.
- **Machine:** Apple M5, macOS 27.2.1, JDK 25.0.5.1, 4 GB heap. GraphHopper commit `70e829363` (12.0-pre3-53), Saxony OpenStreetMap extract `sachsen-260101`.

## How to run

All commands are run from the repo root. GraphHopper, the map data and Kieker are not committed; set them up first.

1. **Java** `25.0.5.1+2-tem` (see `.sdkmanrc`): `sdk env install`
2. **GraphHopper** at the pinned commit:
   ```bash
   git clone https://github.com/graphhopper/graphhopper.git
   cd graphhopper && git checkout 70e829363 && mvn clean install -DskipTests && cd ..
   ```
3. **Map data:**
   ```bash
   mkdir -p data
   wget -O data/sachsen-260101.osm.pbf https://download.geofabrik.de/europe/germany/sachsen-260101.osm.pbf
   ```
   If that dated extract is gone, use the latest one from <https://download.geofabrik.de/europe/germany/sachsen.html>.
4. **Kieker:** put `kieker-2.0.4-bytebuddy.jar` from the [Kieker releases](https://github.com/kieker-monitoring/kieker/releases) in `tools/`.
5. **Tools:** [k6](https://k6.io), and Python 3 with `requests`, `numpy`, `scipy` and `matplotlib`.

**Artifact 1:** start the server, then run the tests:

```bash
java -Xmx4g -Ddw.graphhopper.datareader.file=data/sachsen-260101.osm.pbf \
  -jar graphhopper/web/target/graphhopper-web-12.0-SNAPSHOT.jar server config.yml
# in another terminal; the server listens on http://localhost:8989
cd artifact1
./execute.sh load results/loadtest_results.csv
./execute.sh stress results/stresstest_results.csv
python3 script.py   # optional: regenerates pairs.json
```

**Artifact 2:** this needs the three modified builds as `artifact2/graphhopper-{1,2,3}.jar`, which are not in this repo. With no server running:

```bash
./artifact2/run_all.sh 10
python3 artifact2/analysis.py
```

**Artifact 3:** this needs `artifact2/graphhopper-1.jar` and the Kieker agent. With no server running:

```bash
./artifact3/run_experiments.sh 5
python3 artifact3/analysis.py   # rewrites template3.txt and template4.txt
```

**Charts:** `python3 charts/make_charts.py` redraws the three charts from the raw results. It also checks every plotted value against the templates.

## Limitations

- Everything ran on one laptop, and the k6 scripts send requests to `localhost`, so the load generator and the server shared the machine. The numbers are not general capacity figures.
- The stress test was run once, and each level lasted only 25 s (5 s ramp and 20 s hold).
- Artifact 3 has only 5 runs per version, and tracing adds overhead (0.68 ms car, 2.90 ms bike).
- `RoutingCHEdgeIteratorImpl.next()` is a suspected cause, not a proven one. It was not traced, and the class comparison of jar 1 against the baseline is not included in this repo.

**Raw data not included.** Because of their size, the raw results and traces are not in this repo:

- the k6 output for Artifacts 2 and 3 (`artifact2/results/`, `artifact3/results/`)
- the Kieker traces (`artifact3/kieker/`)
- the three modified jars

The summarised results are in the `template*.txt` files and each artifact's `README`. The Artifact 1 k6 output is included in `artifact1/results/`. `charts/make_charts.py` needs the raw files, so it only runs where they exist.
