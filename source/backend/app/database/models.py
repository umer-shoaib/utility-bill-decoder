"""SQLite persistence (SQLAlchemy 2.x). Originals, raw extractions and canonical results are kept separate."""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import get_settings


def _now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Bill(Base):
    __tablename__ = "bills"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)            # bill_id (file stem or upload id)
    image_sha256: Mapped[str] = mapped_column(String(64), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    image_path: Mapped[str] = mapped_column(Text)                             # immutable original copy
    mime: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProcessingRun(Base):
    __tablename__ = "processing_runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    bill_id: Mapped[str] = mapped_column(ForeignKey("bills.id"), index=True)
    status: Mapped[str] = mapped_column(String(16))                           # succeeded / failed
    config: Mapped[dict] = mapped_column(JSON)
    stages: Mapped[list] = mapped_column(JSON, default=list)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)


class ExtractionResult(Base):
    __tablename__ = "extraction_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), index=True)
    source: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(16))
    raw: Mapped[dict] = mapped_column(JSON)


class CanonicalBill(Base):
    __tablename__ = "canonical_bills"
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), primary_key=True)
    bill_id: Mapped[str] = mapped_column(String(64), index=True)
    canonical: Mapped[dict] = mapped_column(JSON)
    level1: Mapped[dict] = mapped_column(JSON)
    classification: Mapped[dict] = mapped_column(JSON)


class FieldEvidence(Base):
    __tablename__ = "field_evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), index=True)
    field: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    detail: Mapped[dict] = mapped_column(JSON)


class ValidationIssue(Base):
    __tablename__ = "validation_issues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), index=True)
    rule: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(8))
    detail: Mapped[str] = mapped_column(Text)


class ReasoningResult(Base):
    __tablename__ = "reasoning_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bill_id: Mapped[str] = mapped_column(String(64), index=True)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    question_id: Mapped[str] = mapped_column(String(16))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    facts: Mapped[dict] = mapped_column(JSON)
    method: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BenchmarkResult(Base):
    __tablename__ = "benchmark_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experiment: Mapped[str] = mapped_column(String(64))
    metrics: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


@lru_cache
def get_sessionmaker():
    s = get_settings()
    eng = create_engine(s.database_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(eng)
    return sessionmaker(eng, expire_on_commit=False)
