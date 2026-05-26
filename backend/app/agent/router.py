"""
Chat & Agent Router — includes:
  POST /chat/sessions          — create session
  GET  /chat/sessions          — list sessions
  POST /chat/sessions/{id}/ask — ask a question (runs LangGraph agent)
  GET  /chat/sessions/{id}/messages — get chat history
  DELETE /chat/sessions/{id}   — delete session

  POST /chat/spaceki-analyze   — specialized Spaceki BOQ analysis
"""

import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.auth.security import get_current_user
from app.db.models import (
    ChatSession, ChatMessage, ReasoningLog, Document, get_db
)
from app.agent.graph import run_agent

router = APIRouter(prefix="/chat", tags=["Chat & Agent"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class CreateSessionRequest(BaseModel):
    document_id: Optional[int] = None
    title: str = "New Chat"
    prompt_version: Optional[str] = None


class AskRequest(BaseModel):
    question: str
    prompt_version: Optional[str] = None   # override per-request


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    sources: Optional[list] = None
    reasoning_log: Optional[list] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SessionResponse(BaseModel):
    id: int
    title: str
    document_id: Optional[int]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AskResponse(BaseModel):
    answer: str
    sources: list
    routing_decision: str
    reasoning_steps: list
    message_id: int


class SpacekiBOQResponse(BaseModel):
    aluminium_summary: str
    glass_summary: str
    project_value_estimate: str
    missing_items: list[str]
    risk_points: list[str]
    suggested_questions: list[str]
    raw_answer: str
    sources: list


# ── Sessions ──────────────────────────────────────────────────────────────────

@router.post("/sessions", response_model=SessionResponse, status_code=201,
             summary="Create a new chat session")
def create_session(
    payload: CreateSessionRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    session = ChatSession(
        auth_user_id=current_user["id"],
        document_id=payload.document_id,
        title=payload.title,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/sessions", response_model=list[SessionResponse], summary="List all chat sessions")
def list_sessions(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return db.query(ChatSession).filter(
        ChatSession.auth_user_id == current_user["id"]
    ).order_by(ChatSession.updated_at.desc()).all()


@router.delete("/sessions/{session_id}", status_code=204, summary="Delete a chat session")
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.auth_user_id == current_user["id"]
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    db.delete(session)
    db.commit()


@router.get("/sessions/{session_id}/messages", response_model=list[MessageResponse],
            summary="Get chat history for a session")
def get_messages(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.auth_user_id == current_user["id"]
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.created_at.asc()).all()

    result = []
    for msg in messages:
        result.append(MessageResponse(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            sources=json.loads(msg.sources) if msg.sources else None,
            reasoning_log=json.loads(msg.reasoning_log) if msg.reasoning_log else None,
            created_at=msg.created_at,
        ))
    return result


# ── Ask (Main Agent Endpoint) ─────────────────────────────────────────────────

@router.post("/sessions/{session_id}/ask", response_model=AskResponse,
             summary="Ask a question — runs the LangGraph agent")
def ask_question(
    session_id: int,
    payload: AskRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Runs the full agentic workflow:
    1. Classify query (document vs general)
    2. Retrieve context from Supabase pgvector
    3. Evaluate relevance
    4. Generate answer with sources
    5. Log all reasoning steps

    Returns the answer, source references, routing decision, and reasoning audit trail.
    """
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.auth_user_id == current_user["id"]
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Build chat history from DB
    past_messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.created_at.asc()).all()

    chat_history = [
        {"role": msg.role, "content": msg.content}
        for msg in past_messages[-10:]  # last 5 exchanges
    ]

    # Save user message
    user_msg = ChatMessage(
        session_id=session_id,
        role="user",
        content=payload.question,
    )
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    # Run agent
    try:
        result = run_agent(
            query=payload.question,
            auth_user_id=current_user["id"],
            chat_history=chat_history,
            document_id=session.document_id,
            prompt_version=payload.prompt_version,
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Agent failed: {e}")

    # Save assistant message + reasoning
    assistant_msg = ChatMessage(
        session_id=session_id,
        role="assistant",
        content=result["answer"],
        sources=json.dumps(result["sources"]),
        reasoning_log=json.dumps(result["reasoning_steps"]),
    )
    db.add(assistant_msg)

    # Update session timestamp + auto-title from first message
    session.updated_at = datetime.utcnow()
    if session.title == "New Chat" and len(past_messages) == 0:
        session.title = payload.question[:60] + ("..." if len(payload.question) > 60 else "")

    db.commit()
    db.refresh(assistant_msg)

    # Log detailed reasoning steps
    for step in result["reasoning_steps"]:
        log = ReasoningLog(
            message_id=assistant_msg.id,
            session_id=session_id,
            step_name=step.get("step", ""),
            step_input=str(step.get("input", "")),
            step_output=str(step.get("output", "")),
            decision=step.get("decision", ""),
            latency_ms=step.get("latency_ms"),
        )
        db.add(log)
    db.commit()

    return AskResponse(
        answer=result["answer"],
        sources=result["sources"],
        routing_decision=result["routing_decision"],
        reasoning_steps=result["reasoning_steps"],
        message_id=assistant_msg.id,
    )


# ── Spaceki BOQ Analyzer ──────────────────────────────────────────────────────

SPACEKI_ANALYSIS_PROMPT = """
You are analyzing a Bill of Quantities (BOQ) PDF for Spaceki, an architectural firm.
Based on the document context provided, extract and return a structured analysis:

1. **Aluminium Summary**: Total aluminium quantities (m², kg, linear meters, units)
2. **Glass Summary**: Types of glass specified (tempered, laminated, double-glazed, etc.) with quantities
3. **Project Value Estimate**: Estimated project cost range based on quantities and specs
4. **Missing Items**: List items that are typically in a BOQ but appear absent or unclear
5. **Risk Points**: Flag ambiguous specs, missing tolerances, unclear scope, or compliance gaps
6. **Suggested Questions**: List 5–8 questions a project manager should ask the client

Document Context:
{context}

Return your response as a JSON object with these exact keys:
aluminium_summary, glass_summary, project_value_estimate,
missing_items (array), risk_points (array), suggested_questions (array)
"""


@router.post("/spaceki-analyze", response_model=SpacekiBOQResponse,
             summary="Spaceki BOQ PDF — structured AI analysis")
def spaceki_analyze(
    payload: AskRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    Specialized Spaceki BOQ analysis endpoint.
    Retrieves BOQ content from pgvector and returns structured JSON with:
    - Aluminium quantities
    - Glass types
    - Project value estimate
    - Missing items
    - Risk points
    - Suggested client questions
    """
    from app.vectorstore.pgvector import similarity_search
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import HumanMessage
    from app.config import get_settings
    import re

    settings_obj = get_settings()

    # Retrieve all relevant chunks for BOQ analysis
    chunks = similarity_search(
        auth_user_id=current_user["id"],
        query=payload.question or "aluminium glass BOQ quantities specifications",
        k=10
    )

    if not chunks:
        raise HTTPException(
            status_code=404,
            detail="No document content found. Please upload a BOQ PDF first."
        )

    context = "\n\n".join(
        f"[{c['document_name']} — chunk {c['chunk_index']}]\n{c['content']}"
        for c in chunks
    )

    llm = ChatGoogleGenerativeAI(
        model=settings_obj.gemini_chat_model,
        api_key=settings_obj.gemini_api_key,
        temperature=0.1,
    )

    response = llm.invoke([
        HumanMessage(content=SPACEKI_ANALYSIS_PROMPT.format(context=context))
    ])

    # Parse JSON response
    raw = response.content
    try:
        # Strip markdown code fences if present
        clean = re.sub(r"```json|```", "", raw).strip()
        data = json.loads(clean)
    except Exception:
        # Fallback — return raw text
        return SpacekiBOQResponse(
            aluminium_summary="Could not parse structured response.",
            glass_summary="",
            project_value_estimate="",
            missing_items=[],
            risk_points=[],
            suggested_questions=[],
            raw_answer=raw,
            sources=[c["document_name"] for c in chunks[:3]],
        )

    return SpacekiBOQResponse(
        aluminium_summary=data.get("aluminium_summary", ""),
        glass_summary=data.get("glass_summary", ""),
        project_value_estimate=data.get("project_value_estimate", ""),
        missing_items=data.get("missing_items", []),
        risk_points=data.get("risk_points", []),
        suggested_questions=data.get("suggested_questions", []),
        raw_answer=raw,
        sources=[
            {"document_name": c["document_name"], "score": c["score"]}
            for c in chunks[:5]
        ],
    )
