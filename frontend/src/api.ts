const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export type DocumentStatus = "processing" | "indexed" | "failed";
export type QueryType = "simple" | "normal" | "ambiguous" | "complex";

export interface DocumentRecord {
  id: string;
  filename: string;
  content_type: string | null;
  file_extension: string;
  source_hash: string;
  status: DocumentStatus;
  chunk_count: number;
  metadata: Record<string, string | number | boolean>;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  items: DocumentRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface SourceCitation {
  document: string;
  section: string;
  chunk_id: string;
}

export interface RetrievedChunk {
  chunk_id: string;
  document: string;
  section: string;
  text: string;
  score: number;
  bm25_score: number;
  vector_score: number;
  metadata: Record<string, string | number | boolean>;
}

export interface QueryAnalysis {
  query_type: QueryType;
  top_k: number;
  reasons: string[];
}

export interface QueryResponse {
  query_id: string | null;
  answer: string;
  cache_hit: boolean;
  latency_ms: number;
  confidence_score: number;
  sources: SourceCitation[];
  chunks: RetrievedChunk[];
  query_analysis: QueryAnalysis;
}

export interface QueryTrace {
  id: string;
  query_text: string;
  query_type: QueryType;
  top_k: number;
  retrieved_chunk_ids: string[];
  model_name: string;
  cache_hit: boolean;
  latency_ms: number;
  confidence_score: number;
  final_answer: string;
  created_at: string;
}

export async function uploadDocument(
  file: File,
  metadata: Record<string, string | number | boolean>
): Promise<DocumentRecord> {
  const body = new FormData();
  body.append("file", file);
  if (Object.keys(metadata).length > 0) {
    body.append("metadata", JSON.stringify(metadata));
  }

  return request<DocumentRecord>("/documents/upload", {
    method: "POST",
    body
  });
}

export async function listDocuments(): Promise<DocumentListResponse> {
  return request<DocumentListResponse>("/documents?limit=50&offset=0");
}

export async function queryGateway(query: string): Promise<QueryResponse> {
  return request<QueryResponse>("/query", {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ query })
  });
}

export async function getQueryTrace(queryId: string): Promise<QueryTrace> {
  return request<QueryTrace>(`/query/${queryId}/trace`);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, init);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const errorPayload = (await response.json()) as { detail?: unknown };
      if (errorPayload.detail) {
        detail = typeof errorPayload.detail === "string"
          ? errorPayload.detail
          : JSON.stringify(errorPayload.detail);
      }
    } catch {
      // Keep the HTTP status fallback when the server does not return JSON.
    }
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

