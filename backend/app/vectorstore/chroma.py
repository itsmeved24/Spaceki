import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_openai import OpenAIEmbeddings
from app.config import get_settings

settings = get_settings()

# Persistent ChromaDB client
_client = None

def get_chroma_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
    return _client


def get_embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        openai_api_key=settings.openai_api_key
    )


def get_user_collection_name(user_id: int) -> str:
    """Each user gets their own isolated ChromaDB collection."""
    return f"user_{user_id}_docs"


def get_or_create_collection(user_id: int) -> chromadb.Collection:
    client = get_chroma_client()
    collection_name = get_user_collection_name(user_id)
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"}
    )


def delete_document_from_collection(user_id: int, document_id: int):
    """Remove all chunks for a specific document from the user's collection."""
    client = get_chroma_client()
    collection_name = get_user_collection_name(user_id)
    try:
        collection = client.get_collection(collection_name)
        # Chunks are stored with metadata: document_id
        collection.delete(where={"document_id": document_id})
    except Exception:
        pass  # Collection may not exist yet


def similarity_search(user_id: int, query: str, k: int = 5) -> list[dict]:
    """Embed query and retrieve top-k similar chunks."""
    embeddings = get_embeddings()
    query_embedding = embeddings.embed_query(query)
    collection = get_or_create_collection(user_id)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(k, collection.count() or 1),
        include=["documents", "metadatas", "distances"]
    )

    chunks = []
    if results["documents"]:
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
            chunks.append({
                "content": doc,
                "metadata": meta,
                "score": round(1 - dist, 4)  # cosine similarity
            })
    return chunks


def add_chunks_to_collection(user_id: int, document_id: int, chunks: list[dict]):
    """Add text chunks with embeddings to the user's ChromaDB collection."""
    embeddings = get_embeddings()
    collection = get_or_create_collection(user_id)

    texts = [c["text"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]
    ids = [c["id"] for c in chunks]

    # Batch embed
    vectors = embeddings.embed_documents(texts)

    collection.add(
        ids=ids,
        embeddings=vectors,
        documents=texts,
        metadatas=metadatas
    )
