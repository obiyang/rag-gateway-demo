import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  DocumentRecord,
  QueryResponse,
  QueryTrace,
  getQueryTrace,
  listDocuments,
  queryGateway,
  uploadDocument
} from "./api";
import "./styles.css";

const FALLBACK_METADATA = "{}";

function App() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [documentTotal, setDocumentTotal] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [metadataText, setMetadataText] = useState(FALLBACK_METADATA);
  const [uploading, setUploading] = useState(false);
  const [query, setQuery] = useState("");
  const [querying, setQuerying] = useState(false);
  const [answer, setAnswer] = useState<QueryResponse | null>(null);
  const [trace, setTrace] = useState<QueryTrace | null>(null);
  const [traceId, setTraceId] = useState("");
  const [traceLoading, setTraceLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void refreshDocuments();
  }, []);

  const indexedCount = useMemo(
    () => documents.filter((document) => document.status === "indexed").length,
    [documents]
  );

  async function refreshDocuments() {
    try {
      const response = await listDocuments();
      setDocuments(response.items);
      setDocumentTotal(response.total);
    } catch (err) {
      setError(formatError(err));
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError("Choose a markdown, text, or PDF file first.");
      return;
    }

    let metadata: Record<string, string | number | boolean>;
    try {
      metadata = parseMetadata(metadataText);
    } catch (err) {
      setError(formatError(err));
      return;
    }

    setUploading(true);
    setError(null);
    try {
      await uploadDocument(file, metadata);
      setFile(null);
      setMetadataText(FALLBACK_METADATA);
      await refreshDocuments();
    } catch (err) {
      setError(formatError(err));
    } finally {
      setUploading(false);
    }
  }

  async function handleQuery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) {
      setError("Enter a question before querying.");
      return;
    }

    setQuerying(true);
    setError(null);
    try {
      const response = await queryGateway(trimmed);
      setAnswer(response);
      if (response.query_id) {
        setTraceId(response.query_id);
        await loadTrace(response.query_id);
      } else {
        setTrace(null);
      }
    } catch (err) {
      setError(formatError(err));
    } finally {
      setQuerying(false);
    }
  }

  async function handleTraceLoad(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!traceId.trim()) {
      setError("Enter a query id to load its trace.");
      return;
    }
    await loadTrace(traceId.trim());
  }

  async function loadTrace(id: string) {
    setTraceLoading(true);
    setError(null);
    try {
      const response = await getQueryTrace(id);
      setTrace(response);
    } catch (err) {
      setError(formatError(err));
    } finally {
      setTraceLoading(false);
    }
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <h1>RAG Gateway</h1>
          <p>Upload internal docs, ask questions, inspect retrieval and trace data.</p>
        </div>
        <div className="status-strip" aria-label="Document index status">
          <span>{indexedCount} indexed</span>
          <span>{documentTotal} total</span>
        </div>
      </header>

      {error && (
        <div className="alert" role="alert">
          {error}
          <button type="button" onClick={() => setError(null)}>
            Dismiss
          </button>
        </div>
      )}

      <section className="workspace-grid">
        <aside className="panel upload-panel" aria-labelledby="upload-title">
          <div className="panel-heading">
            <h2 id="upload-title">Documents</h2>
            <button type="button" className="secondary" onClick={() => void refreshDocuments()}>
              Refresh
            </button>
          </div>

          <form className="stack" onSubmit={(event) => void handleUpload(event)}>
            <label className="field">
              <span>File</span>
              <input
                type="file"
                accept=".md,.markdown,.txt,.pdf"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
            </label>

            <label className="field">
              <span>Metadata JSON</span>
              <textarea
                value={metadataText}
                rows={4}
                spellCheck={false}
                onChange={(event) => setMetadataText(event.target.value)}
              />
            </label>

            <button type="submit" disabled={uploading}>
              {uploading ? "Uploading..." : "Upload document"}
            </button>
          </form>

          <div className="document-list" aria-label="Uploaded documents">
            {documents.length === 0 ? (
              <p className="empty">No documents indexed yet.</p>
            ) : (
              documents.map((document) => (
                <article key={document.id} className="document-row">
                  <div>
                    <strong>{document.filename}</strong>
                    <span>{document.chunk_count} chunks</span>
                  </div>
                  <StatusBadge status={document.status} />
                </article>
              ))
            )}
          </div>
        </aside>

        <section className="panel query-panel" aria-labelledby="query-title">
          <div className="panel-heading">
            <h2 id="query-title">Ask</h2>
            {answer && <Metric label="Latency" value={`${answer.latency_ms} ms`} />}
          </div>

          <form className="query-form" onSubmit={(event) => void handleQuery(event)}>
            <label className="field grow">
              <span>Question</span>
              <textarea
                value={query}
                rows={4}
                placeholder="How do I authenticate against the API?"
                onChange={(event) => setQuery(event.target.value)}
              />
            </label>
            <button type="submit" disabled={querying}>
              {querying ? "Searching..." : "Query"}
            </button>
          </form>

          <AnswerPanel answer={answer} />
        </section>

        <aside className="panel trace-panel" aria-labelledby="trace-title">
          <div className="panel-heading">
            <h2 id="trace-title">Trace</h2>
            {answer?.query_analysis && (
              <span className="pill">{answer.query_analysis.query_type}</span>
            )}
          </div>

          <form className="trace-form" onSubmit={(event) => void handleTraceLoad(event)}>
            <label className="field">
              <span>Query ID</span>
              <input
                value={traceId}
                placeholder="Paste query_id"
                onChange={(event) => setTraceId(event.target.value)}
              />
            </label>
            <button type="submit" className="secondary" disabled={traceLoading}>
              {traceLoading ? "Loading..." : "Load trace"}
            </button>
          </form>

          <TracePanel trace={trace} answer={answer} />
        </aside>
      </section>
    </main>
  );
}

function AnswerPanel({ answer }: { answer: QueryResponse | null }) {
  if (!answer) {
    return <p className="empty answer-empty">Query results will appear here.</p>;
  }

  return (
    <div className="answer-layout">
      <section className="answer-box">
        <div className="answer-meta">
          <Metric label="Cache" value={answer.cache_hit ? "Hit" : "Miss"} />
          <Metric label="Confidence" value={answer.confidence_score.toFixed(2)} />
          <Metric label="Top K" value={String(answer.query_analysis.top_k)} />
        </div>
        <p>{answer.answer}</p>
      </section>

      <section>
        <h3>Sources</h3>
        {answer.sources.length === 0 ? (
          <p className="empty">No citations returned.</p>
        ) : (
          <div className="source-list">
            {answer.sources.map((source) => (
              <article key={source.chunk_id} className="source-row">
                <strong>{source.document}</strong>
                <span>{source.section}</span>
                <code>{source.chunk_id}</code>
              </article>
            ))}
          </div>
        )}
      </section>

      <section>
        <h3>Retrieved Chunks</h3>
        {answer.chunks.length === 0 ? (
          <p className="empty">No chunks returned.</p>
        ) : (
          <div className="chunk-list">
            {answer.chunks.map((chunk) => (
              <details key={chunk.chunk_id} className="chunk-row">
                <summary>
                  <span>{chunk.document}</span>
                  <span>{chunk.score.toFixed(2)}</span>
                </summary>
                <p>{chunk.text}</p>
                <div className="chunk-metrics">
                  <code>{chunk.chunk_id}</code>
                  <span>BM25 {chunk.bm25_score.toFixed(2)}</span>
                  <span>Vector {chunk.vector_score.toFixed(2)}</span>
                </div>
              </details>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function TracePanel({ trace, answer }: { trace: QueryTrace | null; answer: QueryResponse | null }) {
  if (!trace) {
    return (
      <div className="trace-empty">
        <p className="empty">Run a query or load a query ID to inspect its trace.</p>
        {answer?.query_id && <code>{answer.query_id}</code>}
      </div>
    );
  }

  return (
    <div className="trace-details">
      <Metric label="Model" value={trace.model_name} />
      <Metric label="Cache" value={trace.cache_hit ? "Hit" : "Miss"} />
      <Metric label="Latency" value={`${trace.latency_ms} ms`} />
      <Metric label="Confidence" value={trace.confidence_score.toFixed(2)} />
      <Metric label="Type" value={trace.query_type} />
      <Metric label="Top K" value={String(trace.top_k)} />

      <div className="trace-answer">
        <span>Final answer</span>
        <p>{trace.final_answer}</p>
      </div>

      <div>
        <span className="label">Retrieved IDs</span>
        <div className="id-list">
          {trace.retrieved_chunk_ids.length === 0 ? (
            <span className="empty">No chunk ids recorded.</span>
          ) : (
            trace.retrieved_chunk_ids.map((chunkId) => <code key={chunkId}>{chunkId}</code>)
          )}
        </div>
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: DocumentRecord["status"] }) {
  return <span className={`status-badge ${status}`}>{status}</span>;
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function parseMetadata(text: string): Record<string, string | number | boolean> {
  const trimmed = text.trim();
  if (!trimmed) {
    return {};
  }

  const parsed = JSON.parse(trimmed) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("Metadata must be a JSON object.");
  }

  const metadata = parsed as Record<string, unknown>;
  for (const [key, value] of Object.entries(metadata)) {
    if (!["string", "number", "boolean"].includes(typeof value)) {
      throw new Error(`Metadata value for "${key}" must be a string, number, or boolean.`);
    }
  }

  return metadata as Record<string, string | number | boolean>;
}

function formatError(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

export default App;

