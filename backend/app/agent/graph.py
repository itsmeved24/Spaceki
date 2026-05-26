"""
LangGraph Agentic Workflow
──────────────────────────
Flow:
  [START]
     │
     ▼
  classify_query ──► "general" ──► general_answer ──► [END]
     │
     ▼ "document"
  retrieve_context
     │
     ▼
  evaluate_context ──► "insufficient" ──► insufficient_answer ──► [END]
     │
     ▼ "sufficient"
  generate_rag_answer
     │
     ▼
  attach_sources
     │
     ▼
  log_reasoning ──► [END]

Every node appends to state["reasoning_steps"] for full audit trail.
"""

import json
import time
from typing import TypedDict, Annotated, Optional
from langgraph.graph import StateGraph, END
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import get_settings
from app.vectorstore.pgvector import similarity_search
from app.prompts.loader import load_prompt

settings = get_settings()


# ── State Schema ─────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    query: str
    auth_user_id: str
    document_id: Optional[int]
    chat_history: list[dict]          # [{"role": "user"|"assistant", "content": "..."}]
    prompt_version: str
    retrieved_chunks: list[dict]
    routing_decision: str             # "general" | "rag" | "insufficient"
    final_answer: str
    sources: list[dict]
    reasoning_steps: list[dict]       # audit log of every node


# ── LLM Factory ──────────────────────────────────────────────────────────────

def get_llm(temperature: float = 0.2) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        api_key=settings.gemini_api_key,
        temperature=temperature,
    )


# ── Node: classify_query ─────────────────────────────────────────────────────

def classify_query(state: AgentState) -> AgentState:
    """
    Decide whether to answer from uploaded documents (RAG) or general LLM knowledge.
    Uses the LLM itself to make this routing decision.
    """
    t0 = time.time()
    llm = get_llm(temperature=0)

    classification_prompt = f"""You are a query router. Given the user's question and context, decide:
- "document": The question is about specific data, numbers, specs, or content that would be in an uploaded document
- "general": The question is general knowledge that doesn't require a specific document

Reply with ONLY one word: "document" or "general"

User question: {state["query"]}
Chat history length: {len(state["chat_history"])} messages
"""
    response = llm.invoke([HumanMessage(content=classification_prompt)])
    decision = response.content.strip().lower()
    if "document" in decision:
        routing = "rag"
    else:
        routing = "general"

    latency = round((time.time() - t0) * 1000, 1)
    step = {
        "step": "classify_query",
        "input": state["query"],
        "output": decision,
        "decision": routing,
        "latency_ms": latency,
    }

    return {
        **state,
        "routing_decision": routing,
        "reasoning_steps": state["reasoning_steps"] + [step],
    }


# ── Node: retrieve_context ───────────────────────────────────────────────────

def retrieve_context(state: AgentState) -> AgentState:
    """Semantic search in Supabase pgvector for the user's query."""
    t0 = time.time()
    chunks = similarity_search(
        auth_user_id=state["auth_user_id"],
        query=state["query"],
        k=6
    )
    latency = round((time.time() - t0) * 1000, 1)
    step = {
        "step": "retrieve_context",
        "input": state["query"],
        "output": f"Retrieved {len(chunks)} chunks",
        "top_score": chunks[0]["score"] if chunks else 0,
        "latency_ms": latency,
    }
    return {
        **state,
        "retrieved_chunks": chunks,
        "reasoning_steps": state["reasoning_steps"] + [step],
    }


# ── Node: evaluate_context ───────────────────────────────────────────────────

def evaluate_context(state: AgentState) -> AgentState:
    """
    Check if retrieved chunks are relevant enough to answer the question.
    Uses cosine similarity threshold from prompt config.
    """
    t0 = time.time()
    prompt_config = load_prompt(state["prompt_version"])
    threshold = prompt_config.get("relevance_threshold", 0.35)

    chunks = state["retrieved_chunks"]
    if not chunks or chunks[0]["score"] < threshold:
        decision = "insufficient"
    else:
        decision = "sufficient"

    latency = round((time.time() - t0) * 1000, 1)
    step = {
        "step": "evaluate_context",
        "input": f"Top score: {chunks[0]['score'] if chunks else 'N/A'}, threshold: {threshold}",
        "output": decision,
        "decision": decision,
        "latency_ms": latency,
    }
    return {
        **state,
        "routing_decision": decision if decision == "insufficient" else "rag",
        "reasoning_steps": state["reasoning_steps"] + [step],
    }


# ── Node: general_answer ─────────────────────────────────────────────────────

def general_answer(state: AgentState) -> AgentState:
    """Answer using general LLM knowledge when no document is needed."""
    t0 = time.time()
    prompt_config = load_prompt(state["prompt_version"])
    llm = get_llm(temperature=0.3)

    messages = [SystemMessage(content=prompt_config["system_prompt"])]
    for msg in state["chat_history"][-6:]:  # last 3 exchanges
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
    messages.append(HumanMessage(
        content=prompt_config["general_prompt"].format(question=state["query"])
    ))

    response = llm.invoke(messages)
    latency = round((time.time() - t0) * 1000, 1)
    step = {
        "step": "general_answer",
        "input": state["query"],
        "output": response.content[:200] + "...",
        "latency_ms": latency,
    }
    return {
        **state,
        "final_answer": response.content,
        "sources": [],
        "reasoning_steps": state["reasoning_steps"] + [step],
    }


# ── Node: insufficient_answer ────────────────────────────────────────────────

def insufficient_answer(state: AgentState) -> AgentState:
    """Return the configured insufficient-information message."""
    prompt_config = load_prompt(state["prompt_version"])
    msg = prompt_config.get(
        "insufficient_response",
        "I don't have enough information in the uploaded documents to answer this."
    )
    step = {
        "step": "insufficient_answer",
        "input": state["query"],
        "output": msg,
        "decision": "insufficient",
        "latency_ms": 0,
    }
    return {
        **state,
        "final_answer": msg,
        "sources": [],
        "reasoning_steps": state["reasoning_steps"] + [step],
    }


# ── Node: generate_rag_answer ────────────────────────────────────────────────

def generate_rag_answer(state: AgentState) -> AgentState:
    """Generate answer grounded in retrieved document chunks."""
    t0 = time.time()
    prompt_config = load_prompt(state["prompt_version"])
    llm = get_llm(temperature=0.2)

    # Format context
    context_parts = []
    for i, chunk in enumerate(state["retrieved_chunks"][:5], 1):
        context_parts.append(
            f"[Source {i} — {chunk['document_name']}, chunk {chunk['chunk_index']}]\n{chunk['content']}"
        )
    context = "\n\n".join(context_parts)

    messages = [SystemMessage(content=prompt_config["system_prompt"])]
    for msg in state["chat_history"][-6:]:
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
    messages.append(HumanMessage(
        content=prompt_config["rag_prompt"].format(
            context=context,
            question=state["query"]
        )
    ))

    response = llm.invoke(messages)
    latency = round((time.time() - t0) * 1000, 1)
    step = {
        "step": "generate_rag_answer",
        "input": f"Query: {state['query']}, chunks_used: {len(state['retrieved_chunks'])}",
        "output": response.content[:200] + "...",
        "latency_ms": latency,
    }

    # Build source references
    sources = [
        {
            "document_name": c["document_name"],
            "chunk_index": c["chunk_index"],
            "score": c["score"],
            "preview": c["content"][:150] + "..."
        }
        for c in state["retrieved_chunks"][:5]
    ]

    return {
        **state,
        "final_answer": response.content,
        "sources": sources,
        "reasoning_steps": state["reasoning_steps"] + [step],
    }


# ── Routing Functions ─────────────────────────────────────────────────────────

def route_after_classify(state: AgentState) -> str:
    return "retrieve_context" if state["routing_decision"] == "rag" else "general_answer"


def route_after_evaluate(state: AgentState) -> str:
    return "generate_rag_answer" if state["routing_decision"] == "rag" else "insufficient_answer"


# ── Build Graph ───────────────────────────────────────────────────────────────

def build_agent_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("classify_query", classify_query)
    graph.add_node("retrieve_context", retrieve_context)
    graph.add_node("evaluate_context", evaluate_context)
    graph.add_node("general_answer", general_answer)
    graph.add_node("generate_rag_answer", generate_rag_answer)
    graph.add_node("insufficient_answer", insufficient_answer)

    graph.set_entry_point("classify_query")

    graph.add_conditional_edges("classify_query", route_after_classify, {
        "retrieve_context": "retrieve_context",
        "general_answer": "general_answer",
    })

    graph.add_edge("retrieve_context", "evaluate_context")

    graph.add_conditional_edges("evaluate_context", route_after_evaluate, {
        "generate_rag_answer": "generate_rag_answer",
        "insufficient_answer": "insufficient_answer",
    })

    graph.add_edge("general_answer", END)
    graph.add_edge("generate_rag_answer", END)
    graph.add_edge("insufficient_answer", END)

    return graph.compile()


# Singleton compiled graph
agent_graph = build_agent_graph()


# ── Public Interface ──────────────────────────────────────────────────────────

def run_agent(
    query: str,
    auth_user_id: str,
    chat_history: list[dict] = None,
    document_id: int = None,
    prompt_version: str = None,
) -> dict:
    """
    Run the LangGraph agent and return:
    - answer: str
    - sources: list[dict]
    - reasoning_steps: list[dict]
    - routing_decision: str
    """
    initial_state: AgentState = {
        "query": query,
        "auth_user_id": auth_user_id,
        "document_id": document_id,
        "chat_history": chat_history or [],
        "prompt_version": prompt_version or settings.prompt_version,
        "retrieved_chunks": [],
        "routing_decision": "",
        "final_answer": "",
        "sources": [],
        "reasoning_steps": [],
    }

    final_state = agent_graph.invoke(initial_state)

    return {
        "answer": final_state["final_answer"],
        "sources": final_state["sources"],
        "reasoning_steps": final_state["reasoning_steps"],
        "routing_decision": final_state["routing_decision"],
    }
