# graphhopper-performance-analysis

Quality of Scalable Software coursework for Lancaster University.

Performance analysis of the [GraphHopper](https://github.com/graphhopper/graphhopper) routing engine.

This repo contains only the config and test scripts. GraphHopper, the OSM map data, the built graph cache and the Kieker tools are large, so they are **not** committed. Follow the steps below to set them up.

## Repository layout

```
.sdkmanrc          Java version (SDKMAN)
config.yml         GraphHopper server config (profiles: car, foot, bike)
artifact1/         Load and stress tests (k6) + route-pair generator (Python)
artifact2/         (to do)
artifact3/         (to do)
```

## Setup

All commands are run from the repo root.

### 1. Java

Java `25.0.5.1+2-tem` (see `.sdkmanrc`). With [SDKMAN](https://sdkman.io):

```bash
sdk env install
```

### 2. GraphHopper (pinned commit)

```bash
git clone https://github.com/graphhopper/graphhopper.git
cd graphhopper
git checkout 70e829363      # version used for this analysis (12.0-pre3-53)
mvn clean install -DskipTests
cd ..
```

This produces `graphhopper/web/target/graphhopper-web-12.0-SNAPSHOT.jar`.

### 3. Map data (Saxony, Germany)

```bash
mkdir -p data
wget -O data/sachsen-260101.osm.pbf \
  https://download.geofabrik.de/europe/germany/sachsen-260101.osm.pbf
```

If that dated extract is no longer available, use the latest one from
<https://download.geofabrik.de/europe/germany/sachsen.html>.

### 4. Kieker (monitoring)

```bash
mkdir -p tools
# Kieker 2.0.4: https://github.com/kieker-monitoring/kieker/releases
#   tools/kieker-2.0.4-bytebuddy.jar
#   tools/log-replayer-2.0.4.zip
```

### 5. Start the GraphHopper server

The first start imports the map and builds the graph cache, which takes a few minutes. Later starts reuse the cache.

```bash
java -Xmx4g \
  -Ddw.graphhopper.datareader.file=data/sachsen-260101.osm.pbf \
  -jar graphhopper/web/target/graphhopper-web-12.0-SNAPSHOT.jar \
  server config.yml
```

To enable Kieker monitoring, add `-javaagent:tools/kieker-2.0.4-bytebuddy.jar`.

The server listens on port `8989`. `config.yml` binds to `0.0.0.0` so it can be reached from outside WSL. Check it with:

```bash
curl http://localhost:8989/health
```

## Artifact 1: load and stress testing

Requirements: [k6](https://k6.io), Python 3 with `requests`.

> **Note:** `URL` in `script.py` and `workload.js` is set to a WSL IP address (`172.23.9.254`). Change it to your server's address, e.g. `http://localhost:8989`.

```bash
cd artifact1

# (optional) regenerate 100 random routable origin/destination pairs (50-60 km apart)
python3 script.py

# load test: 1 VU for 5 minutes
k6 run loadtest.js

# stress test: arrival rate ramps from 2 to 100 req/s
k6 run stresstest.js
```

Each test iteration sends three requests: a car route, a bike route, and a bike route through a via point.
