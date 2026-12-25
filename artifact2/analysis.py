# Compares each jar with the baseline using Welch's t-test
# Inspiration from: https://www.geeksforgeeks.org/machine-learning/welchs-t-test-in-python/

import csv
from pathlib import Path

import numpy as np
import scipy.stats as stats

RESULTS = Path(__file__).parent / "results"
VERSIONS = ["baseline", "1", "2", "3"]
ROUTES = ["car", "bike"]
WARMUP = 60    
ALPHA = 0.01   


def run_mean(file, route):
    with open(file) as f:
        rows = [(int(r["timestamp"]), float(r["metric_value"]))
                for r in csv.DictReader(f)
                if r["metric_name"] == "http_req_duration" and r["name"] == route]
    start = rows[0][0]
    return np.mean([ms for time, ms in rows if time - start >= WARMUP])


def load(version, route):
    return np.array([run_mean(f, route)
                     for f in sorted(RESULTS.glob(f"{version}_run*.csv"))])


def cohens_d(a, b):
    return (b.mean() - a.mean()) / np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)


print("""===Metadata===
CPU=Apple M5
OS=macOS 27.2.1
JDK=25.0.5.1""")

for route in ROUTES:
    base = load("baseline", route)
    print(f"==={route.capitalize()}===")
    print("Baseline:")
    print(f"Mean={base.mean():.4f}")
    print(f"StdDev={base.std(ddof=1):.4f}")
    print(f"n={len(base)}")

    for v in VERSIONS[1:]:
        jar = load(v, route)
        result = stats.ttest_ind(jar, base, equal_var=False)   # Welch's t-test
        t_crit = stats.t.ppf(1 - ALPHA / 2, result.df)
        print(f"v{v}:")
        print(f"Mean={jar.mean():.4f}")
        print(f"StdDev={jar.std(ddof=1):.4f}")
        print(f"tCrit={t_crit:.4f}")
        print("test=Welch's t-test (two-sided)")
        print(f"tValue={result.statistic:.4f}")
        print(f"isChange={'true' if abs(result.statistic) > t_crit else 'false'}")
        print(f"effectSize={cohens_d(base, jar):.4f}")
        print(f"n={len(jar)}")
