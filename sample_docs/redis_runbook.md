# Redis Runbook

## Purpose

Redis is used for query response caching, rate-limit counters, and short-lived
workflow state. Redis should never be the only source of truth for customer data.

## TTL Configuration

Cache TTLs should be short enough to avoid stale answers but long enough to reduce
repeat-query latency. For RAG query results, start with a five-minute TTL. Increase
the TTL only for stable documentation sets and low-risk answers.

Recommended TTL defaults:

- Query response cache: 300 seconds.
- Retrieved chunk cache: 300 seconds.
- Rate-limit counters: 60 seconds.
- Temporary workflow state: 900 seconds.

## Cache Invalidation

When documentation is reindexed, cache keys associated with the old index version
should be invalidated. If versioned cache keys are used, deploy the new index
version first and let old keys expire naturally.

## Operational Alerts

Alert when memory usage exceeds 75 percent, eviction rate stays above baseline for
five minutes, or command latency exceeds 50 milliseconds at P95.

