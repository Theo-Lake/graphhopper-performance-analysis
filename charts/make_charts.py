# Makes the three README charts and checks them against the templates.
#   stress_test.png  - Artifact 1: throughput and p95 latency per load level
#   regression.png   - Artifact 2: mean car and bike latency, baseline and jars 1-3
#   tracing.png      - Artifact 3: time per call of the methods that slowed down most
# Needs the raw k6 results (artifact1/results, artifact2/results), which are not on GitHub.
# Run from the repo root: .venv/bin/python charts/make_charts.py   (needs numpy, matplotlib)
import csv
import re
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "charts"

BLUE, ORANGE, GRAY = "#2a78d6", "#eb6834", "#8f8d87"
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb",
    "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
})

problems = []


def check(label, got, expected, tol):
    ok = abs(got - expected) <= tol
    if not ok:
        problems.append(f"{label}: chart {got:.4f}, template {expected:.4f}")
    return ok


def read_template(path):
    """key=value lines of a template, grouped by its ===Section=== headers."""
    sections, current = defaultdict(dict), ""
    for line in path.read_text().splitlines():
        if line.startswith("==="):
            current = line.strip("= ")
        elif "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            sections[current][key.strip()] = value.strip()
    return sections


# ---------- 1. Stress test (Artifact 1) ----------

def stress_test():
    rows = defaultdict(list)
    with open(ROOT / "artifact1/results/stresstest_results.csv") as f:
        for r in csv.DictReader(f):
            if r["metric_name"] in ("iterations", "http_reqs", "http_req_duration", "http_req_failed"):
                rows[r["metric_name"]].append((int(r["timestamp"]), float(r["metric_value"])))
    t0 = min(t for values in rows.values() for t, _ in values)

    # Each level is 25 s (5 s ramp + 20 s hold). The 20 s hold is seconds 4-24 after
    # the first timestamp in the CSV; this window reproduces template1.txt.
    levels = []
    for k in range(1, 51):
        lo, hi = 25 * (k - 1) + 4, 25 * (k - 1) + 24
        pick = lambda m: [v for t, v in rows[m] if lo <= t - t0 < hi]
        durations = pick("http_req_duration")
        levels.append({"offered": 2 * k,
                       "its": len(pick("iterations")) / 20,
                       "rps": len(pick("http_reqs")) / 20,
                       "mean": np.mean(durations),
                       "p95": np.percentile(durations, 95),
                       "errors": np.mean(pick("http_req_failed"))})

    template = read_template(ROOT / "artifact1/template1.txt")
    for k, lv in enumerate(levels, 1):
        t = [float(x) for x in template["StressTest"][f"L{k}"].split(";")]
        check(f"stress L{k} achieved it/s", lv["its"], t[1], 0.0051)
        check(f"stress L{k} req/s", lv["rps"], t[2], 0.0051)
        check(f"stress L{k} mean ms", lv["mean"], t[3], 0.5)
        check(f"stress L{k} p95 ms", lv["p95"], t[4], 0.5)
        check(f"stress L{k} error rate", lv["errors"], t[5], 0.0005)

    # Stable = achieved >= 95% of offered and error rate < 1% (criterion in template1.txt)
    breaking = next(k for k, lv in enumerate(levels, 1)
                    if lv["its"] < 0.95 * lv["offered"] or lv["errors"] >= 0.01)
    max_rps = max(lv["rps"] for lv in levels[:breaking - 1])
    if f"L{breaking}" != template["Result"]["BreakingPoint"]:
        problems.append(f"breaking point: chart L{breaking}, template {template['Result']['BreakingPoint']}")
    check("max throughput req/s", max_rps, float(template["Result"]["MaxThroughput"]), 0.051)

    x = [lv["offered"] for lv in levels]
    bp = levels[breaking - 1]["offered"]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(8, 6.2), sharex=True)
    top.plot(x, [lv["rps"] for lv in levels], color=BLUE, lw=2, marker="o", ms=4)
    top.set_ylabel("Achieved throughput (req/s)")
    top.set_ylim(0, max_rps * 1.2)
    top.annotate(f"max {max_rps:.1f} req/s", (levels[breaking - 2]["offered"], max_rps),
                 xytext=(2, 7), textcoords="offset points", ha="right", va="bottom", color=INK)

    bottom.plot(x, [lv["p95"] for lv in levels], color=BLUE, lw=2, marker="o", ms=4)
    bottom.set_yscale("log")
    bottom.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    bottom.set_ylabel("p95 latency (ms, log scale)")
    bottom.axhline(500, color=MUTED, lw=1, ls=":")
    bottom.text(100, 500, "500 ms threshold", color=MUTED, ha="right", va="bottom")
    bottom.set_xlabel("Offered load (iterations/s, 3 requests each)")

    for ax in (top, bottom):
        ax.axvline(bp, color=ORANGE, lw=1.5, ls="--")
    top.text(bp + 2, top.get_ylim()[1] * 0.85, f"breaking point:\n{bp} it/s (L{breaking})",
             color=INK, va="top")
    fig.suptitle("Artifact 1: stress test of the baseline server", x=0.02, ha="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "stress_test.png", dpi=150)
    plt.close(fig)
    return breaking, max_rps


# ---------- 2. Regression (Artifact 2) ----------

def run_mean(file, route, warmup=60):
    """Same as artifact2/analysis.py: mean http_req_duration of one route, first 60 s removed."""
    with open(file) as f:
        rows = [(int(r["timestamp"]), float(r["metric_value"])) for r in csv.DictReader(f)
                if r["metric_name"] == "http_req_duration" and r["name"] == route]
    start = rows[0][0]
    return np.mean([ms for t, ms in rows if t - start >= warmup])


def regression():
    results = ROOT / "artifact2/results"
    versions = ["baseline", "1", "2", "3"]
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.8))
    for ax, route in zip(axes, ["car", "bike"]):
        means, sds = [], []
        for v in versions:
            runs = np.array([run_mean(f, route) for f in sorted(results.glob(f"{v}_run*.csv"))])
            means.append(runs.mean())
            sds.append(runs.std(ddof=1))
            check(f"regression {route} {v} n", len(runs), 10, 0)
        # template2.txt lists Mean/StdDev for baseline, v1, v2, v3 in that order
        section = (ROOT / "artifact2/template2.txt").read_text().split(f"==={route.capitalize()}===")[1]
        section = section.split("===")[0]
        t_means = [float(m) for m in re.findall(r"Mean=([\d.]+)", section)]
        t_sds = [float(s) for s in re.findall(r"StdDev=([\d.]+)", section)]
        changes = re.findall(r"isChange=(\w+)", section)
        for v, m, s, tm, ts in zip(versions, means, sds, t_means, t_sds):
            check(f"regression {route} {v} mean", m, tm, 0.00005)
            check(f"regression {route} {v} sd", s, ts, 0.00005)

        labels = ["Baseline", "Jar 1", "Jar 2", "Jar 3"]
        colors = [GRAY, BLUE, BLUE, BLUE]
        ax.bar(labels, means, yerr=sds, color=colors, width=0.6, capsize=4,
               error_kw={"ecolor": INK, "elinewidth": 1})
        for i, m in enumerate(means):
            note = " *" if i > 0 and changes[i - 1] == "true" else ""
            ax.annotate(f"{m:.2f}{note}", (i, m + sds[i]), xytext=(0, 3),
                        textcoords="offset points", ha="center", va="bottom")
        ax.set_title(f"{route.capitalize()} route", loc="left")
        ax.set_ylabel("Mean latency (ms)")
        ax.set_ylim(0, max(np.add(means, sds)) * 1.18)
        ax.grid(axis="x", visible=False)
    fig.suptitle("Artifact 2: mean latency over 10 runs per version (error bars: 1 SD)",
                 x=0.02, ha="left", fontweight="bold")
    fig.text(0.02, 0.01, "* significant change vs baseline (Welch's t-test, alpha = 0.01)", color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "regression.png", dpi=150)
    plt.close(fig)


# ---------- 3. Tracing (Artifact 3) ----------

def tracing(top=6):
    """Reads template4.txt, the per-method summary of the Kieker traces (raw traces are ~19 GB)."""
    text = (ROOT / "artifact3/template4.txt").read_text()
    methods = []
    for block in text.split("\n==Method ")[1:]:
        signature = block.split("==")[0].split(" ", 1)[1]
        values = dict(re.findall(r"^(\w+)=(.+)$", block, re.M))
        base_mean, jar_mean = [float(m) for m in re.findall(r"^Mean=([\d.]+)", block, re.M)]
        base_sd, jar_sd = [float(s) for s in re.findall(r"^StdDev=([\d.]+)", block, re.M)]
        if values["isChange"] == "true" and float(values["tValue"]) > 0:
            name = re.search(r"([\w$]+)\.([\w$]+)\(", signature)
            methods.append({"name": f"{name.group(1)}.{name.group(2)}()", "signature": signature,
                            "base": base_mean, "jar": jar_mean, "base_sd": base_sd, "jar_sd": jar_sd,
                            "t": float(values["tValue"])})
    methods.sort(key=lambda m: m["jar"] / m["base"], reverse=True)
    chosen = methods[:top][::-1]

    fig, ax = plt.subplots(figsize=(8, 4.2))
    y = np.arange(len(chosen))
    h = 0.36
    ax.barh(y + h / 2, [m["base"] for m in chosen], h, xerr=[m["base_sd"] for m in chosen],
            color=BLUE, label="Baseline", error_kw={"ecolor": INK, "elinewidth": 1, "capsize": 3})
    ax.barh(y - h / 2, [m["jar"] for m in chosen], h, xerr=[m["jar_sd"] for m in chosen],
            color=ORANGE, label="Jar 1", error_kw={"ecolor": INK, "elinewidth": 1, "capsize": 3})
    for i, m in enumerate(chosen):
        ax.annotate(f"{m['base']:.2f} → {m['jar']:.2f} µs", (m["jar"] + m["jar_sd"], i - h / 2),
                    xytext=(4, 0), textcoords="offset points", va="center", color=INK, fontsize=8.5)
    ax.set_yticks(y, [m["name"] for m in chosen])
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlim(None, max(m["jar"] + m["jar_sd"] for m in chosen) * 6)
    ax.set_xlabel("Mean time per call, car requests (µs, log scale)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False)
    fig.suptitle("Artifact 3: traced methods that slowed down most in jar 1 (error bars: 1 SD, 5 runs)",
                 x=0.02, ha="left", fontweight="bold", fontsize=10.5)
    fig.tight_layout()
    fig.savefig(OUT / "tracing.png", dpi=150)
    plt.close(fig)
    return chosen[::-1]


breaking, max_rps = stress_test()
print(f"stress_test.png: breaking point L{breaking}, max throughput {max_rps:.2f} req/s")
regression()
print("regression.png: written")
for m in tracing():
    print(f"tracing.png: {m['name']:<45} {m['base']:.4f} -> {m['jar']:.4f} us  (t = {m['t']:.2f})")

if problems:
    print(f"\n{len(problems)} value(s) differ from the templates:")
    print("\n".join(problems))
else:
    print("\nAll plotted values match the templates (within their rounding).")
