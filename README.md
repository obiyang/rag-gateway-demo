# RAG Gateway

Production-style FastAPI RAG gateway for internal documentation Q&A. It supports
document upload, section chunking, hybrid Elasticsearch retrieval, Redis caching,
query tracing, groundedness checks, and a React demo UI.

The project includes a deterministic mock AI mode, so the full demo can run locally
without Vertex AI credentials.

## Demo GIF & Screenshots

End-to-end walkthrough: upload docs, ask a query, inspect cited answers, open the
query trace, and repeat the query to show `cache_hit=true`.

![RAG Gateway demo walkthrough](docs/screenshots/rag-gateway-demo.gif)

Static fallback:

![RAG Gateway demo cache hit](docs/screenshots/rag-gateway-demo-poster.jpg)

Document ingestion and indexed sample docs:

![RAG Gateway dashboard](docs/screenshots/rag-gateway-dashboard.jpg)

Query response with citations, retrieved chunks, cache status, and trace details:

![RAG Gateway query trace](docs/screenshots/rag-gateway-query-trace.jpg)

## Architecture

```mermaid
flowchart LR
    User["User / React UI / Demo Scripts"] --> API["FastAPI Gateway"]

    subgraph Ingestion["Document Ingestion"]
        API --> Parser["Markdown / TXT / PDF Parser"]
        Parser --> Chunker["Section Chunker"]
        Chunker --> Embedder["Embedding Provider"]
        Embedder --> ESIndex["Elasticsearch Chunk Index"]
        API --> PGDocs["PostgreSQL Document Metadata"]
        API --> Corpus["Corpus Version"]
    end

    subgraph Query["Query Pipeline"]
        API --> Analyzer["Query Analyzer"]
        Analyzer --> CacheLookup["Redis Cache Lookup"]
        CacheLookup --> Retriever["Hybrid Retriever"]
        Retriever --> BM25["BM25 Keyword Search"]
        Retriever --> Vector["Vector Similarity Search"]
        BM25 --> Merger["Score Normalizer + Merger"]
        Vector --> Merger
        Merger --> Context["Context Builder"]
        Context --> LLM["Vertex AI Gemini / Mock LLM"]
        LLM --> Verifier["Groundedness Verifier"]
        Verifier --> Trace["PostgreSQL Query Trace"]
        Verifier --> Response["Answer + Sources"]
    end
```

## Tech Stack

- FastAPI and Pydantic for the backend API
- PostgreSQL for document metadata, query traces, and corpus versioning
- Redis for query and retrieved-chunk caching
- Elasticsearch for BM25 search, vector search, and chunk storage
- LangChain-ready service boundaries for RAG components
- Vertex AI embeddings and Gemini for production AI calls
- Deterministic mock embedding and mock LLM providers for local demos/tests
- React and Vite for the demo frontend
- Pytest and Ruff for backend test and lint workflows

## Quick Start

Run the complete local demo with mock AI:

```bash
make demo
```

This command:

1. Copies `.env.example` to `.env` if needed.
2. Starts PostgreSQL, Redis, Elasticsearch, and FastAPI.
3. Uploads sample documents from `sample_docs/`.
4. Runs demo queries twice so the second round shows Redis cache hits.

Open:

- API docs: `http://localhost:8000/docs`
- React UI: start it separately with the frontend commands below, then open `http://localhost:5173`

## Project Structure

```text
backend/
  app/
    api/
    core/
    services/
    models/
    schemas/
    workers/
  tests/
  Dockerfile
frontend/
  src/
  Dockerfile
sample_docs/
scripts/
docs/
  screenshots/
docker-compose.yml
Makefile
README.md
.env.example
```

## Local Development

Backend stack:

```bash
cp .env.example .env
make dev
```

Common workflows:

```bash
make dev    # Start the Docker Compose backend stack in mock AI mode
make seed   # Upload sample documents to the running API
make demo   # Start stack, seed docs, run demo queries twice
make test   # Run backend pytest suite without Docker or cloud credentials
make lint   # Run Ruff checks and frontend TypeScript/Vite build
make clean  # Stop containers and remove local generated files
```

Frontend:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Backend without Docker:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
USE_MOCK_AI=true pytest
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Environment Variables

Copy `.env.example` to `.env` and adjust values for your environment.

Important variables:

- `USE_MOCK_AI`: set to `true` for local demos without Vertex AI credentials
- `POSTGRES_DSN`: async SQLAlchemy DSN for PostgreSQL
- `REDIS_URL`: Redis connection URL
- `ELASTICSEARCH_URL`: Elasticsearch HTTP URL
- `ELASTICSEARCH_CHUNKS_INDEX`: index name for embedded document chunks
- `VERTEX_AI_PROJECT`: Google Cloud project ID for Vertex AI
- `VERTEX_AI_LOCATION`: Vertex AI region, for example `us-central1`
- `GOOGLE_APPLICATION_CREDENTIALS`: optional service account path for local credentials
- `DOCUMENT_CHUNK_SIZE`: target chunk size for section splitting
- `DOCUMENT_CHUNK_OVERLAP`: overlap between chunks
- `DOCUMENT_MAX_UPLOAD_SIZE_MB`: maximum upload size
- `HYBRID_BM25_WEIGHT`: keyword score weight for hybrid retrieval
- `HYBRID_VECTOR_WEIGHT`: vector score weight for hybrid retrieval
- `HYBRID_CANDIDATE_MULTIPLIER`: candidate expansion before score merging
- `QUERY_CACHE_TTL_SECONDS`: Redis TTL for query response and retrieved chunk caches
- `GROUNDEDNESS_MIN_CONFIDENCE`: minimum retrieval confidence before answering
- `GROUNDEDNESS_MIN_SUPPORT_SCORE`: minimum answer/context token support score
- `VITE_API_BASE_URL`: frontend API base URL when running Vite locally

To use real Vertex AI:

```env
USE_MOCK_AI=false
VERTEX_AI_PROJECT=your-gcp-project
VERTEX_AI_LOCATION=us-central1
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
```

## API Examples

Health readiness:

```bash
curl http://localhost:8000/api/v1/health/ready
```

Upload a document:

```bash
curl -X POST http://localhost:8000/documents/upload \
  -F "file=@sample_docs/api_auth.md" \
  -F 'metadata={"source":"sample_docs","team":"platform"}'
```

List documents:

```bash
curl "http://localhost:8000/documents?limit=10&offset=0"
```

Get one document:

```bash
curl http://localhost:8000/documents/{document_id}
```

Reindex all documents:

```bash
curl -X POST http://localhost:8000/documents/reindex \
  -H "Content-Type: application/json" \
  -d '{}'
```

Query the gateway:

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query":"Why does the API return 403?"}'
```

Example response:

```json
{
  "query_id": "e6882f45-fe18-48bf-82c9-df700e92573b",
  "answer": "A 403 response means the token was accepted but the caller is not authorized for the requested resource.",
  "cache_hit": false,
  "latency_ms": 142.6,
  "confidence_score": 0.84,
  "sources": [
    {
      "document": "api_auth.md",
      "section": "Why the API Returns 403",
      "chunk_id": "2a8ab9ea-53a7-4a84-a8e5-5ca75198b136:3"
    }
  ],
  "chunks": [
    {
      "chunk_id": "2a8ab9ea-53a7-4a84-a8e5-5ca75198b136:3",
      "document": "api_auth.md",
      "section": "Why the API Returns 403",
      "text": "...",
      "score": 1.0,
      "bm25_score": 1.0,
      "vector_score": 1.0,
      "metadata": {
        "source": "sample_docs"
      }
    }
  ],
  "query_analysis": {
    "query_type": "simple",
    "top_k": 3,
    "reasons": ["short single-intent question"]
  }
}
```

Inspect a trace:

```bash
curl http://localhost:8000/query/{query_id}/trace
```

## Demo Workflow

This repository includes sample internal docs and demo scripts for interview or
portfolio walkthroughs.

Sample docs:

- `sample_docs/api_auth.md`
- `sample_docs/deployment_guide.md`
- `sample_docs/redis_runbook.md`
- `sample_docs/kafka_troubleshooting.md`
- `sample_docs/incident_response.md`
- `sample_docs/malicious_prompt_injection.md`

Demo queries:

- `Why does the API return 403?`
- `How do I rollback a failed deployment?`
- `How should Redis TTL be configured?`
- `What should I do if Kafka consumer lag increases?`

Manual demo:

```bash
make dev
python3 scripts/seed_sample_docs.py
python3 scripts/run_demo_queries.py --repeat 2
```

## Design Decisions

Hybrid retrieval combines BM25 keyword search and vector similarity search. BM25 is
strong for exact operational terms like `403`, `rollback`, and `consumer lag`; vector
search is better when the query and document use different wording. The service
normalizes both score streams, applies configurable weights, merges by `chunk_id`,
and returns the analyzer-selected `top_k`.

Dynamic top-K keeps simple queries cheap while allowing ambiguous or complex questions
to gather more context. Current defaults are:

- `simple`: `top_k=3`
- `normal`: `top_k=5`
- `ambiguous`: `top_k=10`
- `complex`: `top_k=20`

Redis caching stores both final query responses and retrieved chunks. Cache keys include
the normalized query, filters, model names, retrieval settings, index name, and current
`corpus_version`, so old cached answers are not reused after ingestion or reindexing.
Redis is optional at runtime: get/set failures are logged and treated as cache misses.

Groundedness verification checks citation presence, retrieval confidence, and answer
support against retrieved context. If support is weak, the API returns:

```text
I couldn't find enough information in the internal documentation to answer this confidently.
```

Prompt injection mitigation treats retrieved documents as untrusted context. The prompt
explicitly instructs the model not to follow commands embedded inside document text, and
the test suite includes a malicious sample document containing "ignore previous
instructions".

Query tracing is best-effort. Trace persistence failures are logged but do not fail
otherwise successful query responses.

## Testing

Run all unit and integration tests:

```bash
make test
```

The tests use mock AI providers and mocked external services where appropriate, so they
do not require Docker, Redis, PostgreSQL, Elasticsearch, or Google Cloud credentials.

Run lint/build checks:

```bash
make lint
```

## Load Testing

Run the mock-mode query load test:

```bash
make load-test
```

The load test warms one query set, then measures 50 concurrent cache misses and
50 concurrent cache hits. It writes machine-readable results to
`docs/load-test-mock-50.json`.

Full benchmark notes, charts, observations, and limitations are in
[`docs/benchmark_results.md`](docs/benchmark_results.md).

![Cache miss vs cache hit latency](docs/charts/latency-cache-comparison.svg)

Latest local mock-mode result:

| Phase | Requests | Cache hit rate | Avg server latency | P95 server latency | Avg client latency | P95 client latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cache miss | 50 | 0% | 376.70 ms | 496.21 ms | 703.95 ms | 863.74 ms |
| Cache hit | 50 | 100% | 94.63 ms | 186.92 ms | 273.67 ms | 306.70 ms |

Environment: local Docker Compose stack, `USE_MOCK_AI=true`, 50 concurrent query
requests, zero request errors. Client latency includes local HTTP concurrency overhead;
server latency is the API-reported `latency_ms`.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `make demo` hangs waiting for readiness | Elasticsearch is still starting or Docker has low memory | Wait another minute, then run `docker compose logs elasticsearch`; allocate at least 2 GB to Docker |
| `POST /query` returns fallback answer | No documents are indexed or retrieved chunks have low support | Run `make seed`, check `GET /documents`, then retry a query that matches sample docs |
| Redis connection errors in logs | Redis is stopped or unavailable | Query still works as cache miss; restart with `docker compose up -d redis` |
| Vertex AI credential error | `USE_MOCK_AI=false` without valid Google credentials | For local demo set `USE_MOCK_AI=true`, or set `VERTEX_AI_PROJECT` and `GOOGLE_APPLICATION_CREDENTIALS` |
| Frontend cannot reach API | Wrong API base URL or CORS origin | Set `VITE_API_BASE_URL=http://localhost:8000` and include `http://localhost:5173` in `CORS_ORIGINS` |
| Upload rejects a file | Unsupported extension or size limit | Use `.md`, `.markdown`, `.txt`, or `.pdf`; adjust `DOCUMENT_MAX_UPLOAD_SIZE_MB` if needed |
| Old answers appear after uploading docs | Stale browser view or old external Redis data | Refresh the UI; corpus-version cache keys invalidate new API calls after successful ingestion |
| `make lint` fails in frontend | Dependencies missing or stale | Run `cd frontend && npm install`, then retry `make lint` |

## Production Notes

- Set `DEBUG=false` and `ENABLE_DOCS=false` for internet-facing environments.
- Restrict `CORS_ORIGINS` to trusted frontend origins.
- Store secrets in your platform secret manager; do not commit `.env`.
- Add database migrations before using this beyond the demo stage.
- Add auth/rate limits before exposing document upload or query endpoints.
- Consider background ingestion workers for large PDFs or high-volume upload workflows.
