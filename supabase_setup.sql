-- ============================================================
-- Spaceki BOQ AI Assistant — Supabase Database Setup
-- Run this entire script in the Supabase SQL Editor ONCE
-- ============================================================

-- 1. Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Document chunks table (stores embeddings for RAG)
-- We drop and recreate it because we are switching from 1536 dimensions (OpenAI) to 768 dimensions (Gemini).
DROP TABLE IF EXISTS document_chunks CASCADE;

CREATE TABLE document_chunks (
    id              BIGSERIAL PRIMARY KEY,
    auth_user_id    TEXT NOT NULL,
    document_id     INTEGER NOT NULL,
    document_name   TEXT NOT NULL,
    chunk_index     INTEGER NOT NULL,
    content         TEXT NOT NULL,
    embedding       VECTOR(768),      -- models/text-embedding-004 dimensions (768)
    metadata        JSONB,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 3. HNSW index for fast approximate nearest-neighbor search
CREATE INDEX IF NOT EXISTS document_chunks_embedding_hnsw_idx
    ON document_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- 4. Index for fast user-scoped queries
CREATE INDEX IF NOT EXISTS document_chunks_user_idx
    ON document_chunks (auth_user_id);

CREATE INDEX IF NOT EXISTS document_chunks_doc_idx
    ON document_chunks (document_id);

-- 5. Row Level Security — each user can only see their own chunks
ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users see own chunks" ON document_chunks;
CREATE POLICY "Users see own chunks"
    ON document_chunks
    FOR ALL
    USING (auth_user_id = auth.uid()::text);

-- 6. Similarity Search RPC Function
-- Used by the backend HTTP Client fallback if direct DB URL is not set.
CREATE OR REPLACE FUNCTION match_documents (
  query_embedding vector(768),
  match_threshold float,
  match_count int,
  user_id text
)
RETURNS TABLE (
  id bigint,
  document_id int,
  document_name text,
  chunk_index int,
  content text,
  metadata jsonb,
  similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    document_chunks.id,
    document_chunks.document_id,
    document_chunks.document_name,
    document_chunks.chunk_index,
    document_chunks.content,
    document_chunks.metadata,
    1 - (document_chunks.embedding <=> query_embedding) AS similarity
  FROM document_chunks
  WHERE document_chunks.auth_user_id = user_id
    AND 1 - (document_chunks.embedding <=> query_embedding) > match_threshold
  ORDER BY document_chunks.embedding <=> query_embedding
  LIMIT match_count;
END;
$$;
