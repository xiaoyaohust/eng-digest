---
title: "Google Maps System Design for Map Tiles, Routing, and Live Traffic"
description: "Design a map and navigation system for one billion daily users with CDN-hosted vector tiles, in-memory multi-level routing, and a GPS stream that refreshes road speeds within three minutes."
date: 2026-12-28
topic: "Real-Time Systems"
level: [staff, principal]
tags: [system-design, maps, routing, stream-processing, cdn, kafka, flink]
featured: true
draft: false
socialImage:
  src: "/social/google-maps.png"
  alt: "Google Maps system design. Map tiles from a CDN, a road graph in memory, and GPS points turned into live road speeds."
  width: 1200
  height: 630
---

A driver in Seattle opens the map, asks for a route to New York, and starts driving. The screen has to fill with streets in a fraction of a second. The route has to come back in 300 ms even though the road network has hundreds of millions of segments. The arrival time has to reflect a jam that formed three minutes ago, measured by other phones on the same road.

Those are three systems with three different bottlenecks. **Viewing the map is a bandwidth problem. Computing a route is a compute problem. Collecting traffic is a write problem.** Putting all three behind one service and one database makes each of them worse. The design here follows one division of labor: tiles live on a CDN, the road graph lives in memory, and GPS points flow through a stream processor. A GPS point has a single use, which is to become the travel time of a road segment, so it never enters an online database.

This is a proposed system design. It does not describe the internal implementation of Google Maps.

## Requirements and boundaries

The system lets users browse a map, plan driving routes, and navigate while driving, with routes and arrival times that reflect live traffic. The scale is one billion daily active users.

<div class="table-scroll" role="region" aria-label="Functional scope" tabindex="0">

| Priority | Scope |
| --- | --- |
| P0.1 Browse the map | As the user pans and zooms, the screen quickly shows the map for that area. |
| P0.2 Plan a route | Given an origin and a destination, return up to three driving routes with turn instructions and an estimated time of arrival (ETA). |
| P0.3 Live traffic | Phones that are navigating upload GPS. The system computes the current speed of each road and uses it for routing, ETAs, and congestion colors. |
| P1.1 Refresh and reroute | Keep the ETA current during the drive, return a new route right after a wrong turn, and suggest a change when traffic ahead gets worse. |
| P1.2 Place search | Turn "Starbucks" or a street address into coordinates. |
| P2.1 Map data releases | Publish new roads and renamed streets on a regular schedule, with rollback. |
| P2.2 Incidents and closures | Accept closures from users or officials and route around them within minutes. |
| P3 Out of scope | Transit and walking, Street View, satellite imagery, business reviews, offline map downloads, multi-stop trips, indoor maps, and a location history timeline. |

</div>

### Three answers that change the design

<div class="table-scroll" role="region" aria-label="Boundary decisions" tabindex="0">

| Question | Assumption here | If the answer were different |
| --- | --- | --- |
| Must routes reflect live traffic? | Yes, with a delay of a few minutes. | Use contraction hierarchies (CH) for faster queries, and drop the entire stream pipeline. |
| Must the system keep each user's location history? | No. Locations serve only to compute traffic. | Add a Cassandra table partitioned by `(user_id, day)`, described under P0.3. |
| Is the base map vector or raster? | Vector tiles for the road map. | Raster moves storage from terabytes to petabytes, with a full copy for every style. |

</div>

The second answer removes a large write cluster and a privacy risk at the same time. The third is the difference between about 1 TB of vector tiles and about 100 PB of images.

### Service targets

<div class="table-scroll" role="region" aria-label="Non-functional requirements" tabindex="0">

| Property | Target |
| --- | --- |
| Map loading | P95 of 100 ms for a single tile on a CDN hit |
| Routing latency | P95 of 300 ms and P99 of 1 s, including long routes across countries |
| Traffic freshness | P95 of 3 minutes from a car passing to the speed affecting routes |
| ETA accuracy | Median error within 10% of the actual travel time |
| Availability | 99.99% for map viewing and routing, and 99.9% for the traffic pipeline, which falls back to historical speeds |
| Durability | Map data must not be lost. A single GPS point can be. |
| Battery and data | At most one upload every 15 seconds while navigating |
| Privacy | Traffic uses anonymous data only, and no published result can reconstruct one person's trip |

</div>

The ETA error and the 99.99% figure are targets chosen for this design. Confirm them with product owners before sizing around them.

## Capacity at one billion daily users

<figure>
  <a href="/images/system-design/google-maps/capacity-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-maps/capacity-en.svg" width="420" height="746" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Peak load at one billion daily users. 3.5M tile requests per second at 88 GB/s fall to 35K at the origin after a 99% CDN hit rate. 10.5M GPS points per second become 700K uploads in 15-second batches. 175K ETA refreshes per second are five times the 35K route requests. Vector tiles take 1 TB against 100 PB of images, the 123 GB road graph fits in a 256 GB machine, and a 1 GB weight set changes by 25 MB per minute." /></a>
  <figcaption>Figure 1. The CDN removes 99% of tile requests, batching removes 14 of every 15 location writes, and the ETA refresh outnumbers routing five to one. The whole drivable road graph fits in one machine.</figcaption>
</figure>

The estimate rests on a few assumptions:

- One billion DAU, each navigating 35 minutes per week on average, with one GPS sample per second while navigating.
- One route request per user per day, and 100 tiles per user per day that miss the phone's own cache, at about 25 KB each.
- Users spread across time zones, with a peak of three times the average.

### Traffic and bandwidth

<div class="table-scroll" role="region" aria-label="Traffic estimate" tabindex="0">

| Item | Calculation | Average | Peak |
| --- | --- | --- | --- |
| GPS points | 1B × 2,100 s ÷ 604,800 s | 3.5M/s | 10.5M/s |
| Location uploads | One batch per 15 points | 230K/s | 700K/s |
| Concurrent navigators | One point per person per second, so equal to the point rate | 3.5M | 10.5M |
| Route requests | 1B ÷ 86,400 s | 12K/s | 35K/s |
| ETA refreshes | Concurrent navigators ÷ 60 s | 58K/s | 175K/s |
| Tile requests | 100B ÷ 86,400 s | 1.2M/s | 3.5M/s |
| Tile bandwidth | Tile requests × 25 KB | 30 GB/s | 88 GB/s, about 700 Gbps |

</div>

Tiles account for nearly all of the bandwidth, and everyone looking at the same place needs the same bytes. That traffic belongs on a CDN. At a 99% hit rate, the origin sees only 35K requests/s.

ETA refreshes arrive five times as often as route requests. If every refresh recomputed the route, the routing fleet would have to grow to six times its size. A refresh therefore has to be a much cheaper operation than a route, and P1.1 makes it one.

### Storage

<div class="table-scroll" role="region" aria-label="Storage estimate" tabindex="0">

| Data | Calculation | Size |
| --- | --- | --- |
| Vector base map | About 120 GB for the global OpenStreetMap tiles, times 10 for richer data | About 1 TB |
| Raster base map, for comparison | Estimate for prerendered images | About 100 PB |
| Global road network | 64M km × 2 directions ÷ 250 m per segment | About 500M directed segments |
| One set of travel times | 500M × 2 bytes | 1 GB |
| Traffic delta per minute | About 5M segments with a visible change × 5 bytes | 25 MB |
| Raw GPS points | 3.5M/s × 86,400 s × about 30 bytes | About 9 TB/day, kept in Kafka for 24 hours |

</div>

The vector figure starts from the Protomaps global file, which stores tiles only to zoom 15 and leaves deeper zooms to the phone. The road length comes from the CIA World Factbook.

The road network is smaller than most people expect. The open source engine OSRM needs about 123 GB of memory to load the global driving network, so a 256 GB machine holds it. Routing does not have to pull pieces of the graph from remote storage during a query, and that fact shapes all of P0.2.

## Architecture and its three paths

<figure>
  <a href="/images/system-design/google-maps/architecture-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-maps/architecture-en.svg" width="420" height="890" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Three paths. Map viewing goes from the client to the CDN and object storage. Routing and search go through the API Gateway to the Routing Service with its in-memory graph and Redis session, or to the Search Service and OpenSearch. GPS uploads go through Location Ingest, cross the asynchronous boundary into Kafka, Flink, and a traffic file in object storage that the Routing Service loads. A weekly Map Build Pipeline reads PostgreSQL and writes new tiles and graphs." /></a>
  <figcaption>Figure 2. Solid lines are synchronous and dashed lines are asynchronous. A GPS upload waits only until Kafka accepts it. Everything below the boundary runs in the background.</figcaption>
</figure>

- **Viewing the map is synchronous.** The phone asks the CDN, and the CDN asks object storage on a miss. No custom online service sits on this path.
- **Computing a route is synchronous.** The phone calls the API Gateway, and the Routing Service computes the answer in memory without querying a database. Place search takes the same gateway to the Search Service and OpenSearch.
- **Collecting traffic is asynchronous.** Points go from the phone through Location Ingest, Kafka, and Flink into a traffic file that the Routing Service loads. The user never waits for this path.

A weekly Map Build Pipeline reads road data and the PostgreSQL source of truth, then writes new versions of the tiles and the road graph to object storage.

<div class="table-scroll" role="region" aria-label="Component responsibilities" tabindex="0">

| Component | Responsibility | When it fails |
| --- | --- | --- |
| CDN | Cache and deliver tiles | Switch to a backup CDN while phones show their local cache |
| Object Storage | Hold tiles, road graph files, and the traffic file for each minute | Machines that already loaded data keep working without updates |
| Routing Service | Keep a whole region's road graph in memory and compute routes and ETAs | Retry on another machine, since all of them hold the same data |
| Search Service and OpenSearch | Search addresses and places | Search stops, but users can still pick a point on the map and navigate |
| Redis | Hold active navigation sessions | The phone recomputes once from its current position |
| Location Ingest | Validate, rate limit, write to Kafka, and return immediately | Some GPS points are lost and traffic gets sparser |
| Kafka `location-points` | Buffer GPS, partitioned by trip | Traffic lags, and phones discard points that are too old |
| Traffic Pipeline (Flink) | Match GPS points to roads and compute the speed of each segment | Traffic ages and gradually falls back to historical speeds |
| Map Build Pipeline | Build new tiles and road graphs every week | The old version stays in service |
| PostgreSQL | Source of truth for places, incidents, and releases | Edits stop, and the read paths are unaffected |

</div>

Kafka earns its place for three reasons. A slow Flink job at peak does not hold up uploads. Points from one trip must be processed in order, which a partition provides. The same data also feeds historical speed statistics and the discovery of new roads.

## Data model and storage choices

Look at the data before choosing the stores.

<div class="table-scroll" role="region" aria-label="Datasets and stores" tabindex="0">

| Data | Size | How it is read | Where it lives |
| --- | --- | --- | --- |
| Base map tiles | About 1 TB, updated weekly | Fetch one file by coordinate | Object storage and CDN |
| Road graph | Hundreds of GB, updated weekly | Random graph access, thousands of nodes per query | Files loaded into memory |
| Traffic | One batch per minute | Every routing machine needs all of it | Files loaded into memory |
| Places | 200M rows, about 200 GB | Search by text and distance | PostgreSQL and OpenSearch |
| Navigation sessions | 10.5M × 2 KB, about 20 GB | Read once a minute by ID | Redis |
| Incidents and releases | Small | Look up by segment or status | PostgreSQL |

</div>

The two largest datasets are both files that are generated once and then read many times. A database adds nothing for them.

### Files in object storage

```text
tiles/{tileset_version}/{z}/{x}/{y}.mvt    vector tile, never modified after release

graph/{region}/{graph_version}/
  nodes.bin        node -> position of its first outgoing edge
  edges.bin        edge_idx -> to_node, length_m, road_class, segment_id
  cells.bin        cells each node belongs to, boundary nodes of each cell (P0.2)
  profiles.bin     segment_id -> free-flow speed, historical speed curve number
  geometry.bin     edge_idx -> polyline and road name, kept on local SSD
  snap_index.bin   spatial index: coordinate -> nearby edge_idx

traffic/{region}/{minute}.bin              changed segments only, full copy every 10 minutes
  segment_id, speed_kmh, confidence, flags(CLOSED)
```

- **A `region` is a landmass you can drive across**, such as the Americas, Eurasia with Africa, or Oceania. A route never crosses regions, so one route needs one machine.
- **`segment_id` is a stable identifier and `edge_idx` is an array position.** Every rebuild changes `edge_idx` and keeps `segment_id` the same wherever possible. Traffic, incidents, and sessions refer to roads by `segment_id`, and each machine translates to `edge_idx` when it loads the data.
- **Historical speeds are stored as curve numbers.** A week has 2,016 five-minute slots, and a separate curve for each of 500M segments would take about 1 TB. Many curves have nearly the same shape. Clustering them into tens of thousands of typical curves and storing one number per segment takes about 2 GB.

### Memory layout of the Routing Service

```text
edges[]            read-only, replaced with each graph_version
weight[edge_idx]   travel time, updated every minute
                   two copies in rotation, one in use and one being written
clique[cell]       shortest time from each entry to each exit of a cell
                   derived from weight, with the same two copies in rotation
```

### PostgreSQL tables

```sql
CREATE TABLE places (
  place_id      BIGINT PRIMARY KEY,
  name          TEXT,
  names         JSONB,            -- names in other languages and aliases
  address       TEXT,
  lat           DOUBLE PRECISION,
  lng           DOUBLE PRECISION,
  category      TEXT,
  popularity    REAL,
  status        TEXT,             -- OPEN | CLOSED
  updated_at    TIMESTAMPTZ
);

CREATE TABLE releases (
  kind          TEXT,             -- TILESET | GRAPH
  region        TEXT,             -- 'global' for TILESET
  version       TEXT,
  status        TEXT,             -- BUILDING | VALIDATED | CANARY | ACTIVE | RETIRED
  rollout_pct   INT,
  created_at    TIMESTAMPTZ,
  PRIMARY KEY (kind, region, version)
);
CREATE UNIQUE INDEX releases_one_active
  ON releases (kind, region) WHERE status = 'ACTIVE';

CREATE TABLE incidents (
  incident_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  region        TEXT,
  segment_id    BIGINT,           -- directed, so a two-way closure is two rows
  type          TEXT,             -- CLOSURE | ACCIDENT | HAZARD
  status        TEXT,             -- REPORTED | CONFIRMED | CLEARED
  source        TEXT,             -- USER | OFFICIAL
  created_at    TIMESTAMPTZ DEFAULT now(),
  updated_at    TIMESTAMPTZ DEFAULT now(),
  expires_at    TIMESTAMPTZ
);
CREATE UNIQUE INDEX incidents_open
  ON incidents (segment_id, type) WHERE status <> 'CLEARED';

CREATE TABLE incident_reports (
  incident_id   BIGINT,
  user_id       BIGINT,
  PRIMARY KEY (incident_id, user_id)
);
```

### Redis sessions and the search index

```text
Redis
  nav:{session_id}   hash, TTL 2 hours, renewed on every access
    region, graph_version, dest, eta
    segments         compressed list of segment_id, 1 to 2 KB

OpenSearch
  places             index sharded by place_id
    name (tokenized, with prefixes), address, category,
    location (geo_point), popularity, status
```

### Which routing algorithm

<div class="table-scroll" role="region" aria-label="Routing algorithm comparison" tabindex="0">

| | A* | CH (contraction hierarchies) | MLD / CRP (chosen) |
| --- | --- | --- | --- |
| Idea | Search toward the destination | Precompute shortcut edges | Split the network into cells and precompute the time to cross each one |
| Long routes | Visits millions of nodes, too slow | Fastest | Milliseconds, about 5 times slower than CH |
| Traffic updates | Take effect immediately | Need new preprocessing, from several hours to more than ten hours for the globe | Recompute weights only, from seconds to a minute |
| Memory | Road network only | Road network and shortcuts | Road network and a small amount of cell data |

</div>

Traffic changes every minute, and that decides it. The shortcuts in CH depend on the current weights, so new weights mean new shortcuts. Multi-Level Dijkstra (MLD), called customizable route planning (CRP) in the research literature, separates where to cut from what each edge costs. The cut depends only on the shape of the network and is redone weekly. A change in weights only requires recomputing the time to cross each cell.

The CRP paper reports processing a new set of weights in a few seconds, and the method was used in Bing Maps. OSRM maintainers have cited about one minute to update traffic for North America, with queries about 5 times slower than CH. Without a live traffic requirement, I would choose CH.

I wrote a small implementation to check this reasoning. It used a synthetic road network with 4.19M nodes and 14.79M edges, a single thread, and 400 random origin and destination pairs. MLD and Dijkstra agreed on every result. The numbers show orders of magnitude only.

<div class="table-scroll" role="region" aria-label="Routing benchmark" tabindex="0">

| Operation | Average time | Nodes visited |
| --- | --- | --- |
| Dijkstra | 349 ms | 1.98M |
| A* | 134 ms | 700K |
| MLD | 4.7 ms | 3,700 |
| MLD, recompute all weights | 6.7 s | n/a |
| MLD, recompute affected cells only (1% of the smallest cells changed) | 2.8 s | n/a |

</div>

### The graph in memory or routing tiles on demand

<div class="table-scroll" role="region" aria-label="Graph loading comparison" tabindex="0">

| | Whole region in memory (chosen) | Tiled graph, fetched from object storage when needed |
| --- | --- | --- |
| Single route | Memory access only | A long route pulls hundreds of tiles and is slow the first time |
| P99 | Stable | Depends on cache hits |
| Each machine | Needs 256 GB of memory | Small memory, cheap |
| Startup | Several minutes to load | Fast |
| Good for | Servers with many requests | Offline navigation on a phone, or regions with little use |

</div>

Many write-ups recommend loading on demand because the global network supposedly does not fit in memory. By the storage estimate above, that premise does not hold. Tiled graphs are still useful for releases and offline downloads. Online routing does not need them.

### Where live traffic lives

<div class="table-scroll" role="region" aria-label="Traffic storage comparison" tabindex="0">

| | One file per minute (chosen) | Redis | Cassandra |
| --- | --- | --- | --- |
| How routing uses it | Download 25 MB and update everything | Look up thousands of edges per route | Look up thousands of edges per route |
| Network requests per route | 0 | Dozens of batched reads | Dozens of batched reads |
| At the moment of an update | The whole set switches, so one route sees consistent data | Old and new values mix | Old and new values mix |
| History of one segment | Scan files, slow | Not supported | Fast, by segment and time |
| Operations | No new component | A high-throughput cluster | A high-write cluster |

</div>

The algorithm touches thousands of edges per route, and every machine ends up needing all of the traffic. Shipping the full set fits that better than looking up one row at a time. Cassandra suits a different requirement, such as a product page that shows a road's speed over the past 24 hours. Nothing reads that today, so the table is not built.

### Where navigation sessions live

<div class="table-scroll" role="region" aria-label="Session storage comparison" tabindex="0">

| | Redis (chosen) | DynamoDB | Carried by the phone |
| --- | --- | --- | --- |
| 175K reads/s | Easy | Possible, and more expensive with per-request pricing | Not needed |
| Data loss | Possible, and one recomputation fixes it | None | Safe as long as the phone is |
| Several devices, shared trips | Supported | Supported | Not supported |
| Upload per refresh | One ID | One ID | A route of 1 to 2 KB |

</div>

Losing a session costs one route computation, which is not worth paying for durability. Without shared trips and in-car displays, I would choose the last column and keep the servers fully stateless.

### Which engine serves place search

<div class="table-scroll" role="region" aria-label="Search engine comparison" tabindex="0">

| | PostgreSQL (PostGIS and pg_trgm) | OpenSearch (chosen) |
| --- | --- | --- |
| Gas stations nearby | Works well with a spatial index | Works |
| Suggestions while typing, typo tolerance | Trigrams cover part of it | Prefix, fuzzy, and multilingual analysis built in |
| Ranking by text, distance, and popularity together | Fetch many candidates and score them in the application | One `function_score` query |
| Synchronization | None | Copied from PostgreSQL, a few seconds behind |

</div>

Combined ranking and multilingual tokenization decide this one. PostgreSQL stays the source of truth for places, and the OpenSearch index can be rebuilt from it at any time. For a single country with a few million places, PostgreSQL alone is enough.

### Consistency boundaries

<div class="table-scroll" role="region" aria-label="Consistency summary" tabindex="0">

| Data | Consistency | Why |
| --- | --- | --- |
| Graph and weights within one route | Must be the same version | Mixing them produces dead ends or wrong times |
| Traffic across machines | May differ by a minute | Users cannot tell |
| GPS points | May be lost or duplicated | They feed a statistic with plenty of samples |
| Map version switch | One PostgreSQL transaction | Only one version can be active at a time |
| Place search | A few seconds behind | A new shop can appear a few seconds late |

</div>

## External APIs

### Map

```http
GET /v1/map/manifest                          (cached for 5 minutes)
200 { "tileset_version": "t2026w52",
      "tile_url": "https://tiles.example.com/t2026w52/{z}/{x}/{y}.mvt",
      "traffic_url": "https://tiles.example.com/traffic/{z}/{x}/{y}.mvt",
      "max_zoom": 15 }

GET https://tiles.example.com/t2026w52/12/656/1430.mvt    (CDN, cached for 1 year)
```

### Routes and navigation

```http
POST /v1/routes
{ "origin": {"lat": 47.61, "lng": -122.33},
  "destination": {"place_id": 7712},
  "departure_time": "now", "avoid": ["TOLLS"] }
200 { "routes": [ {
        "duration_s": 1520, "distance_m": 18400, "polyline": "...",
        "steps": [ { "instruction": "RIGHT", "road": "Pine St", "distance_m": 320 } ],
        "route_token": "<signed: graph_version + segments>" } ] }

POST /v1/navigation-sessions
{ "route_token": "..." }
200 { "session_id": "n-81f3" }

GET /v1/navigation-sessions/n-81f3/eta?passed_segments=57
200 { "remaining_s": 940, "better_route": null, "next_refresh_s": 60 }

POST /v1/navigation-sessions/n-81f3/reroute
{ "location": {...}, "heading": 270 }
```

- **Routing uses POST.** An origin and a destination are sensitive, and a URL would carry them into the logs of every layer. The results are also close to uncacheable, as P0.2 explains.
- **`route_token` carries the whole route.** It holds the signed `graph_version` and segment list. A user sees three routes and picks one, so the server has no reason to store all three in advance. The signature keeps a client from submitting an altered route.

### Locations, search, and incidents

```http
POST /v1/location-batches
{ "trip_id": "<random, new for every trip>", "seq": 41,
  "points": [ { "t": 0, "lat": ..., "lng": ..., "speed": 13.2, "heading": 88, "acc": 6 } ] }
202

POST /v1/places/search
{ "query": "starb", "near": {...}, "autocomplete": true }

POST /v1/incidents
{ "location": {...}, "heading": 90, "type": "CLOSURE" }
```

<div class="table-scroll" role="region" aria-label="Status codes" tabindex="0">

| Status | Meaning | Client action |
| --- | --- | --- |
| `202` | GPS batch received, processing not guaranteed | Delete the local batch |
| `404 NO_ROUTE` | No drivable route between the two points | Suggest another mode of travel |
| `409 GRAPH_EXPIRED` | The session's graph version is no longer served | Request a new route from the current position |
| `429` / `503` | Overloaded | Drop GPS batches, retry route requests with backoff |

</div>

## P0.1 Browse the map

A screen can stop at any position and any zoom level, so the combinations are endless. Rendering each request on the server is too expensive to compute and impossible to cache, and 3.5M requests/s at 700 Gbps is not traffic to serve from your own machines.

Cut the world in advance into a fixed grid of tiles, each with a unique number `(z, x, y)`. The phone works out which tiles its screen needs and fetches them straight from the CDN. A tile holds the geometry of roads and buildings, and the phone draws it.

<figure>
  <a href="/images/system-design/google-maps/tiles-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-maps/tiles-en.svg" width="420" height="864" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Tile 11/328/715 splits into four children, including Seattle tile 12/656/1430, and is scaled up as a placeholder until they load. Lookups go from memory to disk, CDN, and object storage. The base map caches for one year and the traffic layer for 60 seconds. A new version rolls out at 1, 5, 20, and 100 percent with cache warming and ETag 304 responses." /></a>
  <figcaption>Figure 3. The parent tile covers the gap while its children load. The base map and the traffic layer have separate lifetimes, and a version switch is spread out so the origin never takes the full load.</figcaption>
</figure>

### From a coordinate to a tile

1. When the app starts, it fetches the manifest and learns the current `tileset_version` and the URL template.
2. From the center point, zoom level, and screen size, the phone computes the tiles it needs, usually 10 to 30:

```text
n = 2^z
x = floor( (lng + 180) / 360 * n )
y = floor( (1 - asinh(tan(lat)) / pi) / 2 * n )      -- lat in radians

Seattle (47.606, -122.332), z = 12   ->   x = 656, y = 1430
```

3. It checks the memory cache, then the disk cache, then the CDN. On a CDN miss, the middle tier of the CDN merges identical requests and fetches the object from storage once.
4. Until a tile arrives, the phone shows the parent tile `(z-1, x/2, y/2)` scaled up by two. The user sees a blurry map turn sharp and never a blank screen.
5. While the user drags, the phone recomputes the tile set about every 100 ms. It fetches the center of the screen first, cancels requests for tiles that have left the screen, and prefetches the next column in the direction of movement.

No database query is involved in finding a tile. The path in the URL is the key in object storage.

### Vector or raster tiles

<div class="table-scroll" role="region" aria-label="Vector and raster tiles" tabindex="0">

| | Raster (PNG) | Vector (chosen) |
| --- | --- | --- |
| Global storage | About 100 PB, one copy per style | About 1 TB, shared by every style |
| Night mode, another language | Download a new set of images | Switch a local style file |
| Rotating and zooming | Blurs | Always sharp |
| Load on the phone | Low, it only places images | High, the GPU draws shapes and lays out text |

</div>

The gap has two causes. Raster stores every zoom level separately, and each extra level multiplies the tile count by four. Vector tiles stop at zoom 15, and the phone scales them from there. Satellite imagery cannot be turned into vectors and stays raster.

### Switching versions without a stampede

The version is part of the URL, and tiles from an old version never change. An update changes only the version in the manifest, so phones start requesting new URLs within 5 minutes. Tiles on one screen come from one version, and roads line up across tile edges.

That rule creates a trap. Every URL changes at the same instant, the CDN hit rate falls to zero, and all 3.5M requests/s reach the origin, which is 100 times the normal load. Three measures prevent it:

- **Roll out in stages.** The manifest returns the old or new version by a hash of the user, at 1%, 5%, 20%, and then 100%, over one to two days.
- **Warm the cache first.** Access logs identify the hottest tiles, which are pushed to the CDN before the switch. A small set of tiles for cities and main roads covers most requests.
- **Skip bytes that did not change.** The ETag is a hash of the content. The phone sends the ETag of the same tile from the old version and gets a `304` when nothing changed. This saves user data and does not reduce the number of origin fetches.

Urgent changes such as closures never wait for a tile release. They travel in the traffic layer, as P2.2 describes.

### Why the grid is z/x/y

The `z/x/y` grid lines up with screen pixels, and each zoom step splits one tile into exactly four. That is what makes the parent tile usable as a placeholder. Geohash splits each cell into 32, and its cells are rectangles of uneven proportions. H3 cells are hexagons. Neither tiles a screen. Both are good indexes for questions like "what is nearby".

### Congestion colors as a separate layer

Congestion is its own tile layer at `traffic/{z}/{x}/{y}` with a TTL of 60 seconds. A small service generates it from the latest traffic file. Merging it into the base map would force the base map down to a 60-second lifetime too.

### Failures and scale

<div class="table-scroll" role="region" aria-label="Map browsing failures" tabindex="0">

| Failure | Effect | Response |
| --- | --- | --- |
| CDN outage in one area | Blank maps in that area | The manifest switches to a backup CDN domain, which phones use on retry |
| Origin overwhelmed by misses | New areas load slowly | The CDN middle tier merges requests, object storage spreads keys by prefix, and origin fetches are rate limited |
| A bad version is published | Users see a wrong map | The manifest points back to the old version. Its tiles still exist, so recovery takes minutes |
| The phone is offline | New areas are missing | Show cached tiles, and download the tiles along the route when navigation starts |

</div>

The CDN scales reads horizontally, so the constraint here is cost. The ways to spend less are a higher hit rate on the phone and smaller tiles. The origin serves about 35K requests/s. Object storage supports at least 5,500 reads/s per partitioned prefix, and tiles spread naturally across `z/x`, so a dozen or so prefixes are enough.

## P0.2 Plan a route

Driving from Seattle to New York means finding the fastest path among hundreds of millions of segments within 300 ms, while the weights change every minute. An ordinary shortest-path search visits millions of intersections and is too slow. Precomputing every answer fails as soon as traffic changes.

MLD cuts the network into several levels of cells and precomputes how long it takes to get from each entry of a cell to each exit. A long route crosses the cells in the middle without looking at the small roads inside. When traffic changes, only the affected cells are recomputed.

<figure>
  <a href="/images/system-design/google-maps/routing-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-maps/routing-en.svg" width="420" height="884" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="The search explores small cells near the start and end and crosses large cells with one clique lookup each. In the benchmark on 4.19M nodes, Dijkstra took 349 ms, A* 134 ms, and MLD 4.7 ms. Traffic updates fill a spare copy of weight and clique, then switch one pointer. The live speed share alpha is 1 up to 30 minutes ahead, falls linearly, and reaches 0 at 90 minutes." /></a>
  <figcaption>Figure 4. The search is detailed only near the two ends. Traffic updates build a second copy of the weights and cliques and switch both together. The farther ahead a segment lies, the less today's live speed counts.</figcaption>
</figure>

The search goes road by road near the origin and the destination, and uses larger cells the farther it is from both. People drive the same way: leave the neighborhood, take the highway, and look at small streets again near the end.

### Partition, customize, query

<div class="table-scroll" role="region" aria-label="MLD phases" tabindex="0">

| Phase | Work | How often | Output |
| --- | --- | --- | --- |
| Partition | Cut the network into 4 to 5 levels of cells, along rivers and railways where possible, so few roads cross a boundary | Weekly, with each new graph | `cells.bin` |
| Customize | Use the current `weight` to compute entry-to-exit times, from small cells up to large ones | Every minute, changed cells only | `clique[cell]` |
| Query | Search from both ends at once until the two searches meet | Every request | A route |

</div>

### One route request

1. The gateway picks the region from the origin coordinate and forwards the request to any Routing Service machine for that region.
2. **Snap to the road.** `snap_index` finds edges within 50 meters of the origin, and the heading narrows them to a few candidates. The destination is handled the same way.
3. **Pin a version.** Record the current version of `weight` and `clique`, and use only that copy for the entire query.
4. **Search.** For each node `v`, decide which level applies. A cell that contains neither the origin nor the destination can be crossed whole. Take the highest level that qualifies:

```text
level(v) = max l such that  cell(v, l) != cell(start, l)
                       and  cell(v, l) != cell(end, l)

if level(v) == 0:
    for edge in out_edges(v):            relax(edge.to,  dist[v] + weight[edge])
else:
    c = cell(v, level(v))
    for exit in boundary(c):             relax(exit,     dist[v] + clique[c][v][exit])
    for edge in out_edges(v) leaving c:  relax(edge.to,  dist[v] + weight[edge])

stop when  forward_min + backward_min >= best_so_far
```

5. **Unpack.** Search again inside each cell the route crossed to recover the actual edges.
6. **Find alternatives.** The two-sided search also exposes short routes through other nodes. Drop those that overlap the best route by more than 80% or take more than 25% longer, and keep at most two.
7. **Compute the ETA.** For these three routes, estimate the time again using the moment the driver will reach each segment, then rank them.
8. Read polylines and road names from `geometry.bin`, merge them into turn instructions, and return.

### Why A* is not enough

A* rules out roads that lead the wrong way and still examines every small road along the way. In my test it visited about a third as many nodes as Dijkstra, while MLD visited about two in a thousand. A* suits short trips within a city. As the main algorithm, it would let long routes set the P99.

### Swapping weights under running queries

`weight` and `clique` each have two copies. A background task writes new traffic into the spare copy, recomputes its cliques, and then switches the pointer. Queries already running finish on the old copy, which is recycled after the last one ends.

**`weight` and `clique` must switch together.** I tested the shortcut of updating only `weight` without recomputing `clique`, and 21 of 40 queries returned a wrong result.

### Traffic now is not traffic later

A road two hours ahead may be jammed now and clear on arrival. Applying current speeds to the whole route is the most common ETA mistake. Segments reached within 30 minutes use live speed, segments reached after 90 minutes use the historical curve, and the ones between blend the two:

```text
t      = expected arrival at this segment - now
alpha  = 1                      if t <= 30 min
         (90 - t) / 60          if 30 < t < 90 min
         0                      if t >= 90 min
speed  = alpha * live_speed + (1 - alpha) * typical_speed(segment, arrival_time)
```

A learned model predicts better. Google has described grouping adjacent segments into supersegments and using a graph neural network (GNN) over live and historical traffic to predict future travel times. The model scores only the final three candidates. It cannot run inside the search, which touches thousands of edges.

For "leave at 8 tomorrow morning", prepare fixed weights from historical speeds: 24 hours for weekdays and 24 for weekends, 48 sets in total. Each set takes a few gigabytes and lives on a dedicated group of machines. The request selects a set by departure time and runs the same query code.

### Turn restrictions and one-way streets

A one-way street is an edge in one direction. A turn restriction cannot be stored on the intersection alone, because whether a left turn is allowed depends on the road you came from. The solution is an edge-based graph. Each directed road becomes a node, and each allowed movement from one road to the next becomes an edge. A forbidden turn has no edge, and turn delays can sit on the edges that remain. The graph grows several times larger, and the 123 GB figure already includes that.

### Why route results are not cached

The hit rate would be very low. Origins and destinations are precise coordinates that almost never repeat, and traffic changes every minute. Rounding coordinates raises the hit rate but can put the origin on the other side of the street, which makes the first instruction wrong. A route takes 10 to 20 ms to compute, so there is little to gain. Place search results are worth caching.

### Rerouting without oscillation

If everyone is sent to the same side street, it jams too. Traffic then swings back and forth: A is jammed so everyone takes B, then B is jammed and everyone returns to A. Three measures damp it. Suggest a change only when it saves at least 2 minutes or 5%. Count the vehicles already routed onto a segment and raise its expected time as it nears capacity. Add a fixed penalty to residential streets, which also keeps through traffic out of neighborhoods.

### Snapping under an overpass

A single GPS point cannot tell the bridge from the road below it. During navigation, the last 30 seconds of the track resolve it, using the matching in P0.3. When the app has just opened there is no track, so several candidates stay active as origins and the choice is corrected after a few dozen meters of driving.

### Failures and scale

<div class="table-scroll" role="region" aria-label="Routing failures" tabindex="0">

| Failure | Effect | Response |
| --- | --- | --- |
| One machine dies | Its in-flight requests fail | The gateway retries elsewhere. Every machine has the same data and no session |
| New machines start slowly | Scaling out lags demand | Ship graph files in the local disk image, and accept traffic only after loading and passing test routes |
| Traffic files stop arriving | Routes use old traffic | After 10 minutes, fade toward historical speeds and mark the response |
| A traffic file is corrupt | Absurd routes everywhere | Validate before loading. Reject a file that moves the average speed by more than 30%, and keep the previous one |
| A new graph has a broken link | Some area becomes unreachable | Compare old and new versions on ten thousand test routes before release (P2.1) |
| Hostile, extremely long requests | CPU exhaustion | Cap visited nodes and time, then fail the request |

</div>

At peak there are 35K route requests/s plus about 12K reroutes/s. With snapping, alternatives, and unpacking, each costs an estimated 20 ms of CPU, which comes to about 950 cores. At 50% utilization that is about 30 machines with 64 cores, or about 60 once they are spread across regions and availability zones.

Every machine is a full copy of its region's graph, so capacity grows linearly with machines. The limits are memory and startup time, with no database in the path. Eurasia with Africa has the largest graph. If it grows too large, processes on one machine can share a single read-only copy in memory.

## P0.3 Live traffic

More than ten million phones produce 10.5M points/s at peak. Each point is off by a few meters to a few dozen, and nothing in the point says which road the car is on. The pipeline has 3 minutes to turn them into the current speed of each road.

Phones upload a batch every 15 seconds into Kafka. Flink first uses the continuous track to work out which segments the car traveled, then aggregates by segment and minute, and writes one file per minute. GPS points stay in Kafka for 24 hours and never reach a database.

<figure>
  <a href="/images/system-design/google-maps/traffic-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-maps/traffic-en.svg" width="420" height="1004" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="Phones upload a batch every 15 seconds and receive 202. Kafka holds points by trip across 512 partitions. Flink matches tracks to roads with an HMM and Viterbi, aggregates one-minute event-time windows with 30 seconds of lateness, smooths and applies privacy filters, and writes a 25 MB file each minute. The delay budget adds 15, 5, 60, 30, 15, and 30 seconds for a maximum of about 2.6 minutes." /></a>
  <figcaption>Figure 5. Raw points become one small file per minute. Most of the delay is deliberate: the window and the wait for late data buy enough cars to trust the number.</figcaption>
</figure>

### From raw points to road speeds

**Upload.** The phone samples every second and sends a batch every 15 seconds with a `trip_id` and an increasing `seq`. Location Ingest validates the format, applies rate limits, writes to Kafka with `key=trip_id` and `acks=1`, and returns `202`.

**Match to the road.** Flink groups by `trip_id` and keeps the recent state of each trip. For each point it finds candidate segments within 50 meters, then picks the sequence that makes the most sense as a whole:

```text
score of one candidate path =
    emission     each point should be close to its road
                 exp( -(distance / gps_error)^2 / 2 )
  * transition   consecutive points should be reachable from each other
                 exp( -| road_distance - straight_distance | / beta )

The Viterbi algorithm finds the sequence of segments with the highest score.
```

Take a highway and a frontage road 15 meters apart. One point cannot separate them. Moving from the frontage road to the highway, however, requires a 2 km detour to the next ramp, which is far from the 15-meter straight line. Such a jump scores extremely low, so the whole track settles on one road. This is the hidden Markov model (HMM) method of Newson and Krumm.

**Time each segment.** The matched track gives the moment the car entered and left each segment. The job emits `(segment_id, enter_time, length_m, travel_s, trip_id)`.

**Aggregate.** Regroup by `segment_id` into one-minute windows of event time, and wait up to 30 seconds for late data:

```sql
SELECT segment_id,
       SUM(length_m) / SUM(travel_s) * 3.6   AS observed_kmh,
       COUNT(DISTINCT trip_id)               AS n
FROM   traversals
GROUP  BY segment_id, TUMBLE(enter_time, INTERVAL '1' MINUTE)
HAVING COUNT(DISTINCT trip_id) >= 3

-- fewer cars, more trust in the historical speed
speed_kmh = (n * observed_kmh + 5 * typical_kmh) / (n + 5)
```

**Publish and load.** Segments whose speed changed by more than 10% go into `traffic/{region}/{minute}.bin`. Each Routing Service machine checks for a new file every 10 seconds, downloads it, translates to `edge_idx`, updates the spare `weight`, recomputes the `clique` of the affected cells, and switches.

### Where three minutes go

<div class="table-scroll" role="region" aria-label="Freshness budget" tabindex="0">

| Stage | Time |
| --- | --- |
| Phone fills a batch | 0 to 15 s |
| Kafka and map matching | About 5 s |
| One-minute window | 0 to 60 s |
| Wait for late data | 30 s |
| Write and download the file | About 15 s |
| Recompute cliques and switch | About 30 s |
| Total | At most about 2.6 minutes |

</div>

### No table of user locations

Many designs include a Cassandra table of user locations. Ask first who reads it. When a route is recomputed, the phone sends its current position. When traffic is computed, the job reads Kafka. No feature needs to look up where a user is. The table would take hundreds of thousands of writes per second with no reader, and add a way to leak private data.

If the product adds a location history timeline, add the table then:

```sql
-- Cassandra, only when a timeline feature needs it
CREATE TABLE location_history (
  user_id bigint,
  day     date,
  ts      timestamp,
  lat     double,
  lng     double,
  PRIMARY KEY ((user_id, day), ts)
) WITH CLUSTERING ORDER BY (ts DESC);
-- the user chooses the TTL
```

Cassandra fits that feature because writes far outnumber reads, each read covers one person's day, and rows need a TTL. All three match its partition model.

### Average speed is distance over time

Two cars cross a 1 km road. One drives at 60 km/h and takes 1 minute. The other drives at 20 km/h and takes 3 minutes. The plain average of the speeds is 40 km/h. Total distance over total time is 2 km in 4 minutes, or 30 km/h. A user wants to know how long the road takes. The average time is 2 minutes, which corresponds to 30 km/h. This is the harmonic mean over equal distances, and a plain average would understate congestion every time.

The instantaneous speed in a GPS reading misleads in another way. A car waiting at a red light reports 0 on a road that is not congested. Entry and exit times include the wait at the light, and that wait is part of the time the user will spend.

### No cars can mean two things

A road without data may be clear or closed, so silence never counts as free-flowing. A highway that normally sees 50 cars a minute and drops to 0 is probably closed. It is marked as suspicious and passed to P2.2 for confirmation. A small road that rarely has cars uses its historical speed. Each segment therefore also stores how many cars are normal for that time of day.

### Fake jams, motorcycles, and duplicates

In 2020 an artist in Berlin pulled a small cart holding 99 phones and made Google Maps show a traffic jam. A single car driving past at normal speed made the jam disappear. The defenses follow from that. Devices that move together at nearly the same position and speed count as one vehicle. Sensors separate walking from driving. A few cars passing normally rule out congestion. New accounts carry less weight, and the ingest layer can pass that on as a coarse trust level without attaching a `user_id`.

Motorcycles slip between stopped cars, and mixing them in makes a jam look mild. Classify the vehicle from acceleration and track shape, and keep separate statistics for cars and motorcycles. This matters most in countries with many motorcycles.

For duplicate batches, Flink remembers the highest `seq` it has processed for each `trip_id` and drops anything at or below it. A duplicate that slips through does little harm, because the count is of distinct `trip_id` values. The same reasoning supports `acks=1`. A broker failure loses a few hundred milliseconds of points, which does not move the average speed, and the lower acknowledgment level reduces latency.

### Privacy in the pipeline

Each navigation generates a random `trip_id`, and `user_id` is never written to Kafka with it. The first and last 200 meters of every trip are removed so that a home address is not exposed. A segment with fewer than 3 distinct trips produces no output.

### Failures and scale

<div class="table-scroll" role="region" aria-label="Traffic pipeline failures" tabindex="0">

| Failure | Effect | Response |
| --- | --- | --- |
| Flink cannot keep up | Traffic gets older and older | Freshness comes first. When the backlog passes 2 minutes, jump to the latest position and drop the points between |
| A phone reconnects and uploads old data | Old speeds mix into current traffic | Assign windows by event time. Data more than 2 minutes late feeds historical statistics only |
| Retry storm from phones | Ingest is saturated | Failed uploads are never retried. The batch is dropped and the next one comes 15 seconds later |
| A track is matched to the wrong road | Wrong speeds on parallel roads | Tracks with low confidence do not count |
| `segment_id` changes with a new graph | Traffic no longer lines up | Ship a mapping between old and new IDs with the release, and publish both versions during the switch |
| The whole pipeline is down | No live traffic | Routing falls back to historical speeds and the app hides congestion colors |

</div>

- **Ingest** handles 700K requests/s at about 500 bytes per batch, or about 350 MB/s. It is stateless and scales horizontally. Kafka uses 512 partitions, each under 1 MB/s.
- **Map matching is the most CPU-intensive step.** At an estimated 20,000 points/s per core, the peak needs about 525 cores.
- **The most effective optimization is to match on the phone.** A phone that is navigating already has the route. While it stays on course it knows its segment and can upload the segment, entry time, and exit time directly. The servers match only trips that are off course or have no route. The cost is having to verify what phones report.
- **Hot segments** see hundreds of cars a minute on a highway at rush hour. Aggregate locally inside the matching tasks first, then merge by `segment_id`, so the data does not pile up on one node.

## P1.1 Refresh and reroute during a trip

With 10.5M people navigating at once, each needs a new ETA every minute. Recomputing the route every time would add five times the load of ordinary routing. A driver who takes a wrong turn, on the other hand, wants a new route within two or three seconds. The answer is three operations, where the most frequent one is the cheapest.

<div class="table-scroll" role="region" aria-label="Navigation cost ladder" tabindex="0">

| Operation | Frequency | Method | Cost |
| --- | --- | --- | --- |
| Detect leaving the route | Every second | On the phone, which already has the route | 0 on the server |
| Refresh the ETA | Every 60 seconds | Add up `weight` along the remaining segments | About 0.1 ms |
| Recompute the route | Off route, or ETA worse by more than 10% | Full route computation | About 20 ms |

</div>

<figure>
  <a href="/images/system-design/google-maps/navigation-en.svg" title="Open full-size diagram"><img src="/images/system-design/google-maps/navigation-en.svg" width="420" height="708" loading="lazy" decoding="async" style="width: 500px; max-width: 100%; height: auto; margin-inline: auto;" alt="On the left, three navigation operations by frequency and cost: a local off-route check every second at no server cost, an ETA refresh every 60 seconds at about 0.1 ms, and a reroute at about 20 ms when off route or more than 10 percent slower. On the right, a closure confirmed by officials or three users becomes a CLOSED flag in the traffic file, and an immutable map release passes 10,000 test routes before one PostgreSQL transaction activates it." /></a>
  <figcaption>Figure 6. The left column shows what a phone costs the servers during a trip. The right column shows the two slower changes that reach the same drivers: closures through the traffic file, and map releases through one transaction.</figcaption>
</figure>

1. The user picks a route, the phone sends its `route_token`, and the server writes `nav:{session_id}` to Redis.
2. Every second the phone compares its position with the route. Three consecutive points more than 30 meters away with a heading that does not match mean the driver has left the route.
3. Every 60 seconds the phone calls `/eta` with the number of segments already passed. The server reads the remaining segments from Redis and adds them up in memory:

```text
HMGET nav:n-81f3  graph_version segments eta

remaining = sum( weight[ edge_idx(seg) ]  for seg in segments[57:] )
if remaining > planned_remaining * 1.10:
    compute a new route, and return it in better_route if it is faster
```

4. After leaving the route, the phone calls `/reroute` with its position and heading. The server returns a new route and overwrites `segments` in Redis.

Segments more than 30 minutes ahead should use the same `alpha` blend as the original ETA, so that the refreshed time and the planned time stay comparable. The operation remains a sum over the remaining segments.

### Choices on the road

- **Polling instead of push.** One light request per phone per minute adds up to 175K/s. Push would need a persistent connection for 10.5M people and a search for everyone affected by each traffic change. Connections drop often on the road, and polling recovers more easily.
- **Tunnels.** The route, instructions, and tiles along the way are downloaded at departure. With no network or GPS, the phone estimates its position from speed and gyroscope, and recovers at the exit.
- **Heading on every reroute.** Without it, the new route is often "make a U-turn". Intersections the driver will reach within a few seconds are also excluded, because there is no time to turn.
- **A graph upgrade during a trip.** The session records its `graph_version`, and the old version stays loaded for 2 hours. An older session gets `409`, and the phone requests a new route from its current position.
- **Restraint with suggestions.** A change is offered only when it saves more than 2 minutes, and a rejected suggestion does not come back.

### Failures and scale

If Redis loses a session, the phone requests a new route from its position and destination, and the user barely notices. The risk is a failed Redis shard, which would send hundreds of thousands of phones to recompute at once. Each phone therefore waits a random 0 to 10 seconds and keeps following the route it already has. ETA refreshes need so little CPU that the routing machines handle them alongside their other work.

## P1.2 Place search

A user who types "starb" expects the Starbucks nearby, and has no interest in a closer spelling match ten thousand kilometers away. PostgreSQL holds the truth, and OpenSearch combines text relevance, distance, and popularity into one score.

The phone waits until typing has paused for 150 ms before it sends a request. The Search Service then queries OpenSearch:

```json
GET places/_search
{ "size": 10,
  "query": { "function_score": {
    "query": { "bool": {
      "must":   { "multi_match": { "query": "starb", "type": "bool_prefix",
                                   "fields": ["name^3", "address"] } },
      "filter": { "term": { "status": "OPEN" } } } },
    "functions": [
      { "gauss": { "location": { "origin": "47.61,-122.33", "scale": "5km" } } },
      { "field_value_factor": { "field": "popularity", "modifier": "log1p" } } ],
    "boost_mode": "multiply" } } }
```

After the user picks a result, the route request carries only its `place_id`. The server reads the coordinates from PostgreSQL or a cache, so a client cannot tamper with them.

- **Searching for New York from Seattle.** Distance lowers the score and never filters a result out. Cities and airports have high popularity and still rank near the top.
- **A house number that is not in the data.** Interpolate between the known numbers at the two ends of the street, and tell the user the position is approximate.
- **A mall whose coordinate is in the middle of the building.** Store the entrance coordinates separately. Otherwise drivers end up at the back door or on an overpass.
- **Keeping OpenSearch in sync.** Read the PostgreSQL change log (CDC) and write from there. If the application wrote to both stores, one failed write would leave them inconsistent.

When OpenSearch is down, cached results for popular prefixes still work, and other users are asked to pick a point on the map. The index can be rebuilt from PostgreSQL at any time. Search volume is on the same order as routing, and adding replicas scales it.

## P2.1 Map data releases

One bad data update could send every route in a country across a bridge that does not exist. Each version is therefore a set of immutable files. Production switches only which version is current, and a rollback switches it back.

A new version goes through these steps:

1. Build the files.
2. Run automatic checks: the network is connected, and total road length changed by less than 1%.
3. Compute 10,000 test routes on both the old and new versions, and have people review the ones that differ widely.
4. Serve 1% of traffic as a trial.
5. Switch in one transaction:

```sql
BEGIN;
UPDATE releases SET status = 'RETIRED'
WHERE kind = 'GRAPH' AND region = 'americas' AND status = 'ACTIVE';
UPDATE releases SET status = 'ACTIVE', rollout_pct = 100
WHERE kind = 'GRAPH' AND region = 'americas' AND version = 'g42' AND status = 'CANARY';
COMMIT;
```

The unique index `releases_one_active` guarantees that a region never has two active versions. The caller must also check that the second `UPDATE` changed exactly one row and roll back otherwise, or the region would be left with no active version.

Tiles and the road graph are separate sets of files, and their versions can differ. A route drawn from mismatched versions drifts off the road. The server therefore returns the polyline, and the phone never looks up a `segment_id` inside its tiles. Two sets built from the same source data should be released together.

Loading a new graph takes several minutes. Machines restart in batches of 10%, and both versions serve traffic during the rollout.

## P2.2 Incidents and closures

Sending drivers into a closed road is the worst experience the product can give them. Trusting any single report invites abuse. Official sources take effect immediately. A user report needs confirmation from three people, or agreement with a sudden disappearance of traffic on that segment.

The report is first matched to a segment, then recorded in one transaction:

```sql
BEGIN;
INSERT INTO incidents (region, segment_id, type, status, source, expires_at)
VALUES ('americas', 9001, 'CLOSURE', 'REPORTED', 'USER', now() + INTERVAL '2 hours')
ON CONFLICT (segment_id, type) WHERE status <> 'CLEARED'
DO UPDATE SET updated_at = now()
RETURNING incident_id;

INSERT INTO incident_reports VALUES (:incident_id, :user_id)
ON CONFLICT DO NOTHING;

UPDATE incidents SET status = 'CONFIRMED'
WHERE incident_id = :incident_id AND status = 'REPORTED'
  AND (SELECT count(*) FROM incident_reports
       WHERE incident_id = :incident_id) >= 3;
COMMIT;
```

Every minute the Traffic Pipeline reads the `CONFIRMED` closures and writes a `CLOSED` flag into the next traffic file. The Routing Service sets the weight of that edge to infinity. No second update mechanism is needed.

A closure must have an expiry time, because nobody remembers to remove it. It also clears automatically once several cars are seen driving through normally. When only one direction is closed, the opposite direction has to stay open.

Write volume is small. The risk is false reports in bulk. Each user can file at most 10 reports a day, and closing more than a set number of main roads at once requires human approval.

## Bottlenecks and signals

<div class="table-scroll" role="region" aria-label="Bottleneck summary" tabindex="0">

| Location | Is it a bottleneck? | Prevention |
| --- | --- | --- |
| Tile bandwidth | Yes, mainly as cost | CDN, phone cache, vector tiles |
| CPU for long routes | Yes, without levels | MLD, which visits only a few thousand nodes |
| CPU for map matching | Yes | Matching on the phone, sampling on roads with high coverage |
| Memory and startup of routing machines | Possibly | Split by region, keep graph files on local disk |
| Origin load during a version switch | Appears suddenly | Staged rollout and cache warming |
| GPS writes | No, once batched | 15-second batches, more Kafka partitions |
| ETA refresh | No | Adds up the remaining segments only |

</div>

Watch these signals, in order of importance:

1. **ETA error.** After each trip, compare the actual time with the estimate at departure, by city and time of day.
2. **Traffic freshness.** The age of the traffic file each routing machine is using.
3. **Routing P99** and the share of requests with no route.
4. **Reroute frequency.** A sudden rise points to an error in the graph or a fault in map matching.
5. **CDN hit rate** and origin request volume.
6. **Map matching confidence** and the Flink backlog.

### Comparison with ride-hailing dispatch

A dispatch system such as Uber's must answer which drivers are nearby, so it stores each driver's latest position by geographic cell. This design needs only the speed of each road and never looks up a person. The two systems collect similar GPS streams and store entirely different things.

### Running in several regions

Compute routes close to the user, and copy the road graph files to each deployment. Process GPS in the region where the car is driving. Tiles are already global through the CDN.

## The trade-off that remains

Tiles are prebuilt files behind a CDN. The phone works out which ones it needs, and none of the system's own servers sit on that path. Routing keeps a whole region's graph in memory and crosses distant areas with precomputed travel times, so a cross-country route touches thousands of nodes where a plain search touches millions, and the weights can still change every minute. Traffic arrives in 15-second batches, is matched to roads, and leaves as one small file that every routing machine loads. User locations are not stored in a database because no feature reads them.

The price is freshness. Traffic is about three minutes old when it reaches a route, because the pipeline waits for enough cars to trust the number. If live traffic did not matter, contraction hierarchies would give faster queries and the whole stream pipeline could go.

## Further reading

- [Customizable Route Planning in Road Networks](https://doi.org/10.1287/trsc.2014.0579), the paper behind MLD and CRP.
- [Hidden Markov Map Matching Through Noise and Sparseness](https://doi.org/10.1145/1653771.1653818), Newson and Krumm's matching method.
- [ETA Prediction with Graph Neural Networks in Google Maps](https://arxiv.org/abs/2108.11482), on supersegments and learned travel times.
- [OSRM disk and memory requirements](https://github.com/Project-OSRM/osrm-backend/wiki/Disk-and-Memory-Requirements), for the size of a planet-wide driving graph.
- [Protomaps basemap downloads](https://docs.protomaps.com/basemaps/downloads), for the size of global vector tiles.
- [Amazon S3 performance guidelines](https://docs.aws.amazon.com/AmazonS3/latest/userguide/optimizing-performance.html), for request rates per prefix.
