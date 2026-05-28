#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

DEFAULT_QUERIES = [
    "Why does the API return 403?",
    "How do I rollback a failed deployment?",
    "How should Redis TTL be configured?",
    "What should I do if Kafka consumer lag increases?",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run demo RAG Gateway queries.")
    parser.add_argument("--api-base", default="http://localhost:8000", help="FastAPI base URL.")
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="Repeat each query to show cache hits.",
    )
    parser.add_argument(
        "--no-trace",
        action="store_true",
        help="Skip trace lookup after each query.",
    )
    parser.add_argument("queries", nargs="*", help="Optional custom queries.")
    args = parser.parse_args()

    api_base = args.api_base.rstrip("/") + "/"
    queries = args.queries or DEFAULT_QUERIES
    latencies: list[float] = []
    cache_hits = 0
    total = 0

    for round_index in range(args.repeat):
        if args.repeat > 1:
            print(f"\n=== Round {round_index + 1}/{args.repeat} ===")

        for query in queries:
            total += 1
            started = time.perf_counter()
            try:
                response = post_json(api_base, "query", {"query": query})
            except RuntimeError as exc:
                print(f"FAIL {query}: {exc}", file=sys.stderr)
                return 1

            client_latency_ms = round((time.perf_counter() - started) * 1000, 2)
            server_latency_ms = float(response.get("latency_ms") or 0.0)
            latencies.append(server_latency_ms)
            cache_hits += 1 if response.get("cache_hit") else 0

            print_query_result(
                query=query,
                response=response,
                client_latency_ms=client_latency_ms,
            )

            query_id = response.get("query_id")
            if query_id and not args.no_trace:
                try:
                    trace = get_json(api_base, f"query/{query_id}/trace")
                except RuntimeError as exc:
                    print(f"  Trace lookup failed: {exc}", file=sys.stderr)
                else:
                    print(
                        "  Trace: "
                        f"type={trace.get('query_type')} "
                        f"top_k={trace.get('top_k')} "
                        f"model={trace.get('model_name')} "
                        f"chunks={len(trace.get('retrieved_chunk_ids', []))}"
                    )

    if latencies:
        print("\n=== Summary ===")
        print(f"Queries: {total}")
        print(f"Cache hits: {cache_hits}/{total}")
        print(f"Average server latency: {round(statistics.mean(latencies), 2)} ms")
        print(f"Max server latency: {round(max(latencies), 2)} ms")

    return 0


def print_query_result(
    query: str,
    response: dict[str, object],
    client_latency_ms: float,
) -> None:
    analysis = response.get("query_analysis") or {}
    sources = response.get("sources") or []
    chunks = response.get("chunks") or []

    print(f"\nQ: {query}")
    print(f"Query ID: {response.get('query_id')}")
    print(
        f"Cache: {'hit' if response.get('cache_hit') else 'miss'} | "
        f"server={response.get('latency_ms')} ms | client={client_latency_ms} ms | "
        f"confidence={response.get('confidence_score')}"
    )
    if isinstance(analysis, dict):
        print(f"Analysis: {analysis.get('query_type')} top_k={analysis.get('top_k')}")

    print("Answer:")
    print(indent(str(response.get("answer") or ""), prefix="  "))

    print("Sources:")
    if isinstance(sources, list) and sources:
        for source in sources:
            if isinstance(source, dict):
                print(
                    f"  - {source.get('document')} / {source.get('section')} "
                    f"({source.get('chunk_id')})"
                )
    else:
        print("  - none")

    if isinstance(chunks, list) and chunks:
        print("Retrieved chunks:")
        for chunk in chunks[:3]:
            if isinstance(chunk, dict):
                print(
                    f"  - {chunk.get('chunk_id')} score={chunk.get('score')} "
                    f"bm25={chunk.get('bm25_score')} vector={chunk.get('vector_score')}"
                )


def post_json(api_base: str, path: str, payload: dict[str, object]) -> dict[str, object]:
    data = json.dumps(payload).encode("utf-8")
    request = Request(
        urljoin(api_base, path),
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    return send_json_request(request)


def get_json(api_base: str, path: str) -> dict[str, object]:
    return send_json_request(Request(urljoin(api_base, path), method="GET"))


def send_json_request(request: Request) -> dict[str, object]:
    try:
        with urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach API: {exc.reason}") from exc


def indent(text: str, prefix: str) -> str:
    return "\n".join(f"{prefix}{line}" for line in text.splitlines())


if __name__ == "__main__":
    raise SystemExit(main())
