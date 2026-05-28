#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import math
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

BASE_QUERIES = [
    "Why does the API return 403?",
    "How do I rollback a failed deployment?",
    "How should Redis TTL be configured?",
    "What should I do if Kafka consumer lag increases?",
    "How should incidents be escalated?",
]


@dataclass(frozen=True)
class QueryResult:
    query: str
    ok: bool
    cache_hit: bool
    server_latency_ms: float
    client_latency_ms: float
    status: str


def main() -> int:
    parser = argparse.ArgumentParser(description="Run RAG Gateway query load tests.")
    parser.add_argument("--api-base", default="http://localhost:8000", help="FastAPI base URL.")
    parser.add_argument("--concurrency", type=int, default=50, help="Concurrent query count.")
    parser.add_argument("--requests", type=int, default=50, help="Requests per measured phase.")
    parser.add_argument(
        "--warmup-concurrency",
        type=int,
        default=10,
        help="Concurrency used to warm cache before the cache-hit phase.",
    )
    parser.add_argument(
        "--json-output",
        help="Optional path to write machine-readable load test results.",
    )
    args = parser.parse_args()

    if args.concurrency <= 0 or args.requests <= 0:
        raise SystemExit("--concurrency and --requests must be positive.")

    report = asyncio.run(run_load_test(args))
    print_report(report)

    if args.json_output:
        with open(args.json_output, "w", encoding="utf-8") as output:
            json.dump(report, output, indent=2)
            output.write("\n")

    return 0 if report["errors"] == 0 else 1


async def run_load_test(args: argparse.Namespace) -> dict[str, Any]:
    api_base = args.api_base.rstrip("/") + "/"
    run_id = uuid.uuid4().hex[:10]
    executor = ThreadPoolExecutor(max_workers=max(args.concurrency, args.warmup_concurrency))
    loop = asyncio.get_running_loop()

    miss_queries = build_queries(args.requests, run_id, "miss")
    hit_queries = build_queries(args.requests, run_id, "hit")

    print(f"API: {api_base.rstrip('/')}")
    print(f"Run ID: {run_id}")
    print(f"Measured requests per phase: {args.requests}")
    print(f"Concurrency: {args.concurrency}")

    print("\nWarming cache-hit query set...")
    warmup = await run_queries(
        api_base=api_base,
        queries=hit_queries,
        concurrency=args.warmup_concurrency,
        loop=loop,
        executor=executor,
    )
    warmup_errors = sum(1 for result in warmup if not result.ok)
    if warmup_errors:
        print(f"Warmup errors: {warmup_errors}")

    print("\nRunning cache-miss phase...")
    miss_results = await run_queries(
        api_base=api_base,
        queries=miss_queries,
        concurrency=args.concurrency,
        loop=loop,
        executor=executor,
    )

    print("Running cache-hit phase...")
    hit_results = await run_queries(
        api_base=api_base,
        queries=hit_queries,
        concurrency=args.concurrency,
        loop=loop,
        executor=executor,
    )

    executor.shutdown(wait=True)

    report = {
        "api_base": api_base.rstrip("/"),
        "run_id": run_id,
        "concurrency": args.concurrency,
        "requests_per_phase": args.requests,
        "warmup": summarize(warmup),
        "cache_miss": summarize(miss_results),
        "cache_hit": summarize(hit_results),
    }
    report["errors"] = (
        report["warmup"]["errors"]
        + report["cache_miss"]["errors"]
        + report["cache_hit"]["errors"]
    )
    return report


def build_queries(count: int, run_id: str, phase: str) -> list[str]:
    queries: list[str] = []
    for index in range(count):
        base = BASE_QUERIES[index % len(BASE_QUERIES)]
        queries.append(f"{base} load_test_run={run_id} phase={phase} request={index}")
    return queries


async def run_queries(
    *,
    api_base: str,
    queries: list[str],
    concurrency: int,
    loop: asyncio.AbstractEventLoop,
    executor: ThreadPoolExecutor,
) -> list[QueryResult]:
    semaphore = asyncio.Semaphore(concurrency)

    async def run_one(query: str) -> QueryResult:
        async with semaphore:
            return await loop.run_in_executor(executor, post_query, api_base, query)

    return await asyncio.gather(*(run_one(query) for query in queries))


def post_query(api_base: str, query: str) -> QueryResult:
    started = time.perf_counter()
    payload = json.dumps({"query": query}).encode("utf-8")
    request = Request(
        urljoin(api_base, "query"),
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=180) as response:
            body = json.loads(response.read().decode("utf-8"))
        client_latency_ms = (time.perf_counter() - started) * 1000
        return QueryResult(
            query=query,
            ok=True,
            cache_hit=bool(body.get("cache_hit")),
            server_latency_ms=float(body.get("latency_ms") or 0.0),
            client_latency_ms=client_latency_ms,
            status="ok",
        )
    except HTTPError as exc:
        client_latency_ms = (time.perf_counter() - started) * 1000
        detail = exc.read().decode("utf-8", errors="replace")
        return QueryResult(
            query,
            False,
            False,
            0.0,
            client_latency_ms,
            f"HTTP {exc.code}: {detail}",
        )
    except URLError as exc:
        client_latency_ms = (time.perf_counter() - started) * 1000
        return QueryResult(query, False, False, 0.0, client_latency_ms, f"URL error: {exc.reason}")
    except Exception as exc:  # noqa: BLE001 - load test should report all per-request failures.
        client_latency_ms = (time.perf_counter() - started) * 1000
        return QueryResult(query, False, False, 0.0, client_latency_ms, repr(exc))


def summarize(results: list[QueryResult]) -> dict[str, Any]:
    ok_results = [result for result in results if result.ok]
    server_latencies = [result.server_latency_ms for result in ok_results]
    client_latencies = [result.client_latency_ms for result in ok_results]
    cache_hits = sum(1 for result in ok_results if result.cache_hit)

    return {
        "requests": len(results),
        "ok": len(ok_results),
        "errors": len(results) - len(ok_results),
        "cache_hits": cache_hits,
        "cache_hit_rate": round(cache_hits / len(ok_results), 4) if ok_results else 0.0,
        "server_latency_ms": latency_stats(server_latencies),
        "client_latency_ms": latency_stats(client_latencies),
        "sample_errors": [result.status for result in results if not result.ok][:3],
    }


def latency_stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"avg": None, "p50": None, "p95": None, "min": None, "max": None}

    ordered = sorted(values)
    return {
        "avg": round(statistics.mean(values), 2),
        "p50": round(percentile(ordered, 0.50), 2),
        "p95": round(percentile(ordered, 0.95), 2),
        "min": round(ordered[0], 2),
        "max": round(ordered[-1], 2),
    }


def percentile(ordered_values: list[float], percentile_value: float) -> float:
    rank = max(1, math.ceil(percentile_value * len(ordered_values)))
    return ordered_values[rank - 1]


def print_report(report: dict[str, Any]) -> None:
    print("\n=== Load Test Summary ===")
    print(f"API: {report['api_base']}")
    print(f"Run ID: {report['run_id']}")
    print(f"Concurrency: {report['concurrency']}")
    print(f"Requests per phase: {report['requests_per_phase']}")
    print_phase("Warmup", report["warmup"])
    print_phase("Cache miss", report["cache_miss"])
    print_phase("Cache hit", report["cache_hit"])
    print(f"\nTotal errors: {report['errors']}")


def print_phase(name: str, summary: dict[str, Any]) -> None:
    server = summary["server_latency_ms"]
    client = summary["client_latency_ms"]
    print(f"\n{name}:")
    print(
        f"  ok={summary['ok']}/{summary['requests']} "
        f"cache_hits={summary['cache_hits']} "
        f"cache_hit_rate={summary['cache_hit_rate'] * 100:.1f}%"
    )
    print(
        "  server latency ms: "
        f"avg={server['avg']} p50={server['p50']} p95={server['p95']} "
        f"min={server['min']} max={server['max']}"
    )
    print(
        "  client latency ms: "
        f"avg={client['avg']} p50={client['p50']} p95={client['p95']} "
        f"min={client['min']} max={client['max']}"
    )
    if summary["sample_errors"]:
        print("  sample errors:")
        for error in summary["sample_errors"]:
            print(f"    - {error}")


if __name__ == "__main__":
    raise SystemExit(main())
