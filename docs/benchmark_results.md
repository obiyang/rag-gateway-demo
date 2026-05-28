# Benchmark Results

This document captures the latest local mock-mode query benchmark for the RAG
Gateway. Raw machine-readable output is stored in
[`load-test-mock-50.json`](load-test-mock-50.json).

## Environment

| Item | Value |
| --- | --- |
| Date captured | 2026-05-28 |
| API base URL | `http://localhost:8000` |
| Deployment mode | Local Docker Compose |
| AI mode | `USE_MOCK_AI=true` |
| LLM provider | Deterministic mock Gemini-compatible provider |
| Embedding provider | Deterministic mock Vertex-compatible provider |
| Backend | FastAPI / Uvicorn |
| Datastores | PostgreSQL, Redis, Elasticsearch |
| Elasticsearch image | `docker.elastic.co/elasticsearch/elasticsearch:8.15.0` |
| PostgreSQL image | `postgres:16-alpine` |
| Redis image | `redis:7-alpine` |
| Sample corpus | 6 markdown docs, 28 indexed chunks |
| Benchmark run ID | `6b4d916f83` |

## Workload Setup

The benchmark was run with:

```bash
python3 scripts/load_test.py \
  --api-base http://localhost:8000 \
  --concurrency 50 \
  --requests 50 \
  --json-output docs/load-test-mock-50.json
```

The script executes three phases:

1. Warm up the cache-hit query set with 50 requests at lower concurrency.
2. Measure cache-miss latency using 50 unique queries that include a run-specific suffix.
3. Measure cache-hit latency by repeating the warmed query set.

The measured path includes query analysis, cache lookup, retrieval, prompt construction,
mock LLM generation, groundedness verification, and best-effort trace persistence.

## Concurrency Level

| Setting | Value |
| --- | ---: |
| Measured concurrency | 50 concurrent query requests |
| Requests per measured phase | 50 |
| Warmup concurrency | 10 |
| Total measured requests | 100 |
| Total request errors | 0 |

## Cache Miss vs Cache Hit Metrics

Server latency is the API-reported `latency_ms`. Client latency includes local HTTP
request overhead from the benchmark runner.

| Phase | Requests | Cache hit rate | Avg server latency | P95 server latency | Avg client latency | P95 client latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cache miss | 50 | 0% | 376.70 ms | 496.21 ms | 703.95 ms | 863.74 ms |
| Cache hit | 50 | 100% | 94.63 ms | 186.92 ms | 273.67 ms | 306.70 ms |

## Charts

### Cache Miss vs Cache Hit Latency

![Cache miss vs cache hit latency](charts/latency-cache-comparison.svg)

### Server Latency

```mermaid
xychart-beta
    title "Server Latency by Cache State"
    x-axis ["Miss avg", "Miss P95", "Hit avg", "Hit P95"]
    y-axis "Latency (ms)" 0 --> 550
    bar [376.70, 496.21, 94.63, 186.92]
```

### Client Latency

```mermaid
xychart-beta
    title "Client Latency by Cache State"
    x-axis ["Miss avg", "Miss P95", "Hit avg", "Hit P95"]
    y-axis "Latency (ms)" 0 --> 900
    bar [703.95, 863.74, 273.67, 306.70]
```

### Cache Hit Rate

```mermaid
xychart-beta
    title "Cache Hit Rate"
    x-axis ["Cache miss phase", "Cache hit phase"]
    y-axis "Hit rate (%)" 0 --> 100
    bar [0, 100]
```

## Observations

- Redis caching reduced average server latency from 376.70 ms to 94.63 ms, about a
  75% reduction.
- Redis caching reduced P95 server latency from 496.21 ms to 186.92 ms, about a
  62% reduction.
- The cache-hit phase returned 50/50 hits with zero request errors.
- Client-side latency is higher than server-reported latency because it includes local
  HTTP concurrency overhead, scheduling, and response parsing in the benchmark runner.
- Warmup latency is lower than the measured cache-miss phase because warmup uses lower
  concurrency and is not intended as the primary miss benchmark.

## Benchmark Limitations

- This is a local Docker Compose benchmark, not a production infrastructure benchmark.
- `USE_MOCK_AI=true` removes real Vertex AI network and model latency, so production
  Gemini calls will be slower and more variable.
- The corpus is intentionally small: 6 sample docs and 28 chunks.
- The benchmark measures query traffic only; it does not mix uploads, reindexing, or
  background ingestion with queries.
- The run is short and does not measure long-duration stability, memory growth, or
  connection pool behavior under sustained load.
- Metrics are limited to avg, P50, P95, min, and max. P99 and detailed component-level
  timing would require additional instrumentation.
- The benchmark runner uses Python standard-library HTTP calls and local threads rather
  than a dedicated load-test engine such as k6, Vegeta, or Locust.
- Local Docker volume/cache state may influence Elasticsearch and PostgreSQL latency.
