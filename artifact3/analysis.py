# Artifact 3 analysis, writes template3.txt and template4.txt
# template3: response time of each Kieker instrumentation (baseline, k6 CSVs, ms)
# template4: Welch's t-test per traced method for car requests, baseline vs jar 1 (Kieker logs, microseconds)
# Run from the repo root: .venv/bin/python artifact3/analysis.py
import csv
from collections import defaultdict
from pathlib import Path
import numpy as np
import scipy.stats as stats

HERE = Path(__file__).parent
RESULTS = HERE / "results"
KIEKER = HERE / "kieker" / "final"
NO_KIEKER = HERE.parent / "artifact2" / "results"   # baseline without Kieker (Artifact 2)
WARMUP = 60     # seconds
ALPHA = 0.01

R = "com.graphhopper.routing"
E1 = [f"{R}.Router"]
E2 = E1 + [f"{R}.ViaRouting", "com.graphhopper.util.PathMerger"]
E3 = E2 + [f"{R}.CHPathCalculator", f"{R}.DijkstraBidirectionCH", f"{R}.AbstractBidirCHAlgo", f"{R}.AbstractBidirAlgo"]
E4 = E3 + [f"{R}.ch.NodeBasedCHBidirPathExtractor", f"{R}.ch.ShortcutUnpacker"]
E5 = [c for c in E4 if c != f"{R}.AbstractBidirAlgo"]
EXPERIMENTS = {"A": ("exp1", E1), "B": ("exp2", E2), "C": ("exp3", E3), "D": ("exp4", E4), "E": ("exp5", E5)}
FINAL = E5


def k6_requests(file):
    """(timestamp, route, duration ms) of every request in a k6 CSV."""
    with open(file) as f:
        return [(int(r["timestamp"]), r["name"], float(r["metric_value"]))
                for r in csv.DictReader(f) if r["metric_name"] == "http_req_duration"]


def without_warmup(requests):
    start = requests[0][0]
    return [r for r in requests if r[0] - start >= WARMUP]


def route_times(file, route):
    return np.array([d for _, name, d in without_warmup(k6_requests(file)) if name == route])


# ---------- template3: response time per instrumentation ----------

def template3():
    lines = []
    for letter, (exp, classes) in EXPERIMENTS.items():
        car = route_times(RESULTS / f"{exp}.csv", "car")
        bike = route_times(RESULTS / f"{exp}.csv", "bike")
        lines += [f"===Instrumentation {letter}===",
                  f"Include={';'.join(classes)}",
                  "Exclude=",
                  f"AverageResponseTimeCar={car.mean():.4f}",
                  f"StandardDeviationCar={car.std(ddof=1):.4f}",
                  f"AverageResponseTimeBike={bike.mean():.4f}",
                  f"StandardDeviationBike={bike.std(ddof=1):.4f}",
                  ""]
    (HERE / "template3.txt").write_text("\n".join(lines[:-1]) + "\n")


# ---------- template4: t-test per method ----------

def kieker_run(version, run):
    """Car requests only. Per method: mean duration per call in microseconds, and mean depth."""
    requests = k6_requests(RESULTS / "final" / f"{version}_run{run}.csv")
    first = (requests[0][0] + WARMUP) * 10**9          # k6 seconds -> Kieker ns
    last = (requests[-1][0] + 1) * 10**9

    calls = defaultdict(lambda: [0, 0, 0])   # method -> [count, total ns, total depth]
    trace = []
    for file in sorted((KIEKER / f"{version}_run{run}").glob("*/*.dat")):
        with open(file) as f:
            for line in f:
                if not line.startswith("$1;"):
                    continue
                # $1;loggingTimestamp;signature;sessionId;traceId;tin;tout;hostname;eoi;ess
                x = line.rstrip("\n").split(";")
                tin, tout, depth = int(x[5]), int(x[6]), int(x[9])
                trace.append((x[2], tout - tin, depth))
                if depth == 0:   # Router.route is written last, so the request is complete
                    # keep car requests (the only ones using CH) after warmup
                    is_car = any(".CHPathCalculator." in m for m, _, _ in trace)
                    if is_car and first <= tin <= last:
                        for m, ns, d in trace:
                            c = calls[m]
                            c[0] += 1
                            c[1] += ns
                            c[2] += d
                    trace = []
    return {m: (total / count / 1000, d / count) for m, (count, total, d) in calls.items()}


def run_mean(file, route):
    return route_times(file, route).mean()


def cohens_d(a, b):
    sd = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    return (b.mean() - a.mean()) / sd if sd > 0 else 0.0


def overhead(route):
    """Response time with the final instrumentation vs. without Kieker (both baseline)."""
    without = np.mean([run_mean(f, route) for f in sorted(NO_KIEKER.glob("baseline_run*.csv"))])
    with_kieker = run_mean(RESULTS / "exp5.csv", route)
    return f"{with_kieker - without:.4f}"


def template4():
    runs = {v: [kieker_run(v, int(f.stem.split("run")[1]))
                for f in sorted((RESULTS / "final").glob(f"{v}_run*.csv"))]
            for v in ["baseline", "1"]}

    methods = sorted(set().union(*runs["baseline"]), key=lambda m: (runs["baseline"][0].get(m, (0, 99))[1], m))
    blocks, suspects = [], []
    for m in methods:
        base = np.array([r[m][0] for r in runs["baseline"] if m in r])
        jar = np.array([r[m][0] for r in runs["1"] if m in r])
        if len(base) < 2 or len(jar) < 2:
            continue
        result = stats.ttest_ind(jar, base, equal_var=False)   # Welch's t-test
        t_crit = stats.t.ppf(1 - ALPHA / 2, result.df)
        change = bool(abs(result.statistic) > t_crit)
        if change and result.statistic > 0:
            depth = np.mean([r[m][1] for r in runs["baseline"]])
            suspects.append((depth, m))
        blocks.append([f"==Method {len(blocks) + 1} {m}==",
                       "Baseline:",
                       f"Mean={base.mean():.4f}",
                       f"StdDev={base.std(ddof=1):.4f}",
                       f"n={len(base)}",
                       "versionWithRegression:",
                       f"Mean={jar.mean():.4f}",
                       f"StdDev={jar.std(ddof=1):.4f}",
                       f"n={len(jar)}",
                       f"tCrit={t_crit:.4f}",
                       "test=Welch's t-test (two-sided)",
                       f"tValue={result.statistic:.4f}",
                       f"isChange={'true' if change else 'false'}",
                       f"effectSize={cohens_d(base, jar):.4f}"])

    # A slower method makes all its callers slower too, so the deepest slower method is the suspect
    suspect = max(suspects)[1] if suspects else "none"
    header = ["===Instrumentation===",
              f"Include={';'.join(FINAL)}",
              "Exclude=",
              f"TracedMethods={len(blocks)}",
              f"OverheadCar={overhead('car')}",
              f"OverheadBike={overhead('bike')}",
              f"MethodWithRegression={suspect}",
              ""]
    text = header + [line for b in blocks for line in b + [""]]
    (HERE / "template4.txt").write_text("\n".join(text[:-1]) + "\n")
    print(f"MethodWithRegression={suspect}")


template3()
template4()
print("Wrote template3.txt and template4.txt")
