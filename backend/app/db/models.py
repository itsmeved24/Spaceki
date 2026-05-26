from sqlalchemy import (
    create_engine, Column, Integer, String, Text,
    DateTime, ForeignKey, Boolean, Float, BigInteger
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.dialects.postgresql import UUID
from datetime import datetime
import uuid

from app.config import get_settings
import os

settings = get_settings()

engine = None
if settings.supabase_db_url:
    try:
        # Attempt to create and connect to the Supabase database
        temp_engine = create_engine(settings.supabase_db_url, pool_pre_ping=True)
        # Attempt a quick connection test
        with temp_engine.connect() as conn:
            pass
        engine = temp_engine
        print("Database: Successfully connected to Supabase PostgreSQL!")
    except Exception as e:
        print(f"Database Warning: Failed to connect to Supabase DB ({settings.supabase_db_url}). Error: {e}")
        print("Database: Falling back to local SQLite database metadata storage...")
        engine = None

if engine is None:
    # Fallback to local SQLite file
    db_dir = os.path.dirname(os.path.abspath(__file__))
    sqlite_path = os.path.join(db_dir, "metadata.db")
    engine = create_engine(
        f"sqlite:///{sqlite_path}",
        connect_args={"check_same_thread": False}
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ── Models ──────────────────────────────────────────────────────────────────
# NOTE: User auth is handled by Supabase Auth (auth.users table).
# We store supplementary profile data in a `profiles` table that references
# Supabase's auth.users UUID.

class Profile(Base):
    """Supplementary user profile linked to Supabase Auth user."""
    __tablename__ = "profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Matches auth.users.id from Supabase
    auth_user_id = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    documents = relationship("Document", back_populates="owner", cascade="all, delete")
    sessions = relationship("ChatSession", back_populates="owner", cascade="all, delete")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    # References auth.users.id (Supabase) — not profiles.id — for simplicity
    auth_user_id = Column(String, ForeignKey("profiles.auth_user_id"), index=True, nullable=False)
    filename = Column(String, nullable=False)
    original_name = Column(String, nullable=False)
    file_type = Column(String, nullable=False)        # pdf | txt
    file_size = Column(BigInteger, nullable=False)
    page_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    status = Column(String, default="processing")     # processing | ready | error
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("Profile", foreign_keys=[auth_user_id],
                         primaryjoin="Document.auth_user_id == Profile.auth_user_id",
                         back_populates="documents")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    auth_user_id = Column(String, ForeignKey("profiles.auth_user_id"), index=True, nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)
    title = Column(String, default="New Chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("Profile", foreign_keys=[auth_user_id],
                         primaryjoin="ChatSession.auth_user_id == Profile.auth_user_id",
                         back_populates="sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String, nullable=False)         # user | assistant
    content = Column(Text, nullable=False)
    sources = Column(Text, nullable=True)         # JSON array of source chunks
    reasoning_log = Column(Text, nullable=True)   # JSON array of agent steps
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("ChatSession", back_populates="messages")


class ReasoningLog(Base):
    """Detailed step-by-step agent reasoning — logged per message."""
    __tablename__ = "reasoning_logs"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("chat_messages.id"), nullable=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)
    step_name = Column(String, nullable=False)    # e.g. classify_query, retrieve_context
    step_input = Column(Text, nullable=True)
    step_output = Column(Text, nullable=True)
    decision = Column(String, nullable=True)      # e.g. "rag" | "general" | "insufficient"
    latency_ms = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ── DB Helpers ───────────────────────────────────────────────────────────────

def init_db():
    """Create all tables (run once at startup or via migration)."""
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
