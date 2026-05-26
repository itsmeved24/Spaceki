"""
Vector store powered by Supabase PostgreSQL + pgvector extension.

If `settings.supabase_db_url` is not set, this module falls back to executing
inserts and RPC search queries using the Supabase HTTP client (`supabase-py`)
with the service role key.
"""

import os
import json
from typing import Any
from sqlalchemy import text
from app.db.models import engine
from app.config import get_settings
from langchain_google_genai import GoogleGenerativeAIEmbeddings

settings = get_settings()

# Ensure the underlying google-genai SDK uses the key from .env / settings,
# overriding any stale OS-level GEMINI_API_KEY / GOOGLE_API_KEY that pydantic
# might have already shadowed when constructing settings.
if settings.gemini_api_key:
    os.environ["GOOGLE_API_KEY"] = settings.gemini_api_key
    os.environ["GEMINI_API_KEY"] = settings.gemini_api_key


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    return GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        api_key=settings.gemini_api_key,
        output_dimensionality=settings.embedding_dimensions,
    )


def add_chunks_to_vectorstore(auth_user_id: str, document_id: int, chunks: list[dict]):
    """
    Embed text chunks and store them in the Supabase `document_chunks` table.
    Each chunk is user-scoped via auth_user_id.
    """
    embeddings_model = get_embeddings()
    texts = [c["text"] for c in chunks]
    vectors = embeddings_model.embed_documents(texts)

    rows = []
    for chunk, vector in zip(chunks, vectors):
        rows.append({
            "auth_user_id": auth_user_id,
            "document_id": document_id,
            "document_name": chunk["metadata"]["document_name"],
            "chunk_index": chunk["metadata"]["chunk_index"],
            "content": chunk["text"],
            "embedding": vector,
            "metadata": chunk["metadata"],  # supabase client serializes dict, SQL needs json string
        })

    if engine.dialect.name == "postgresql":
        # Use direct SQL connection via SQLAlchemy.
        # NOTE: Postgres `::type` cast collides with SQLAlchemy's `:param` placeholder
        # syntax, so we use CAST(... AS type) to disambiguate.
        insert_sql = text("""
            INSERT INTO document_chunks
                (auth_user_id, document_id, document_name, chunk_index, content, embedding, metadata)
            VALUES
                (:auth_user_id, :document_id, :document_name, :chunk_index, :content,
                 CAST(:embedding AS vector), CAST(:metadata AS jsonb))
        """)
        with engine.begin() as conn:
            for row in rows:
                sql_row = row.copy()
                sql_row["embedding"] = str(row["embedding"])  # vector accepts text repr like '[0.1, 0.2, ...]'
                sql_row["metadata"] = json.dumps(row["metadata"])
                conn.execute(insert_sql, sql_row)
    else:
        # Fallback to Supabase client HTTP insert
        from app.db.supabase_client import get_supabase_admin
        supabase = get_supabase_admin()
        # Insert in batches of 100 to avoid request body size limits
        batch_size = 100
        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]
            supabase.table("document_chunks").insert(batch).execute()


def similarity_search(auth_user_id: str, query: str, k: int = 5) -> list[dict]:
    """
    Embed query and perform cosine similarity search in Supabase pgvector.
    Results are scoped to the requesting user only.
    """
    embeddings_model = get_embeddings()
    query_vector = embeddings_model.embed_query(query)

    if engine.dialect.name == "postgresql":
        # Use direct SQL connection via SQLAlchemy.
        # Use CAST(... AS vector) to avoid collision between Postgres `::type` cast
        # and SQLAlchemy `:param` placeholder syntax.
        search_sql = text("""
            SELECT
                id,
                document_id,
                document_name,
                chunk_index,
                content,
                metadata,
                1 - (embedding <=> CAST(:query_vec AS vector)) AS similarity
            FROM document_chunks
            WHERE auth_user_id = :user_id
            ORDER BY embedding <=> CAST(:query_vec AS vector)
            LIMIT :k
        """)

        with engine.connect() as conn:
            result = conn.execute(search_sql, {
                "query_vec": str(query_vector),
                "user_id": auth_user_id,
                "k": k,
            })
            rows = result.fetchall()

        return [
            {
                "content": row.content,
                "document_id": row.document_id,
                "document_name": row.document_name,
                "chunk_index": row.chunk_index,
                "metadata": json.loads(row.metadata) if isinstance(row.metadata, str) else (row.metadata or {}),
                "score": round(float(row.similarity), 4),
            }
            for row in rows
        ]
    else:
        # Fallback to Supabase RPC match_documents
        from app.db.supabase_client import get_supabase_admin
        supabase = get_supabase_admin()
        res = supabase.rpc("match_documents", {
            "query_embedding": query_vector,
            "match_threshold": 0.0,
            "match_count": k,
            "user_id": auth_user_id
        }).execute()

        rows = res.data or []
        return [
            {
                "content": row["content"],
                "document_id": row["document_id"],
                "document_name": row["document_name"],
                "chunk_index": row["chunk_index"],
                "metadata": row["metadata"] or {},
                "score": round(float(row["similarity"]), 4),
            }
            for row in rows
        ]


def delete_document_vectors(auth_user_id: str, document_id: int):
    """Remove all chunks for a specific document from the vectorstore."""
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM document_chunks WHERE auth_user_id = :uid AND document_id = :did"),
                {"uid": auth_user_id, "did": document_id}
            )
    else:
        from app.db.supabase_client import get_supabase_admin
        supabase = get_supabase_admin()
        supabase.table("document_chunks").delete().eq("auth_user_id", auth_user_id).eq("document_id", document_id).execute()
