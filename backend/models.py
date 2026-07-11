"""
SQLAlchemy ORM models for the Interview Trainer Agent.

All models use UUID string primary keys generated via ``uuid4()``.
JSON-serialisable fields (skills, strengths, etc.) are stored as ``Text``
columns containing JSON strings — the application layer is responsible for
serialisation / deserialisation.
"""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Column,
    String,
    Text,
    Float,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def _generate_uuid() -> str:
    """Return a new random UUID4 as a string."""
    return str(uuid4())


# ── Resume ───────────────────────────────────────────────────────────────────


class Resume(Base):
    """Parsed resume data uploaded by the candidate."""

    __tablename__ = "resumes"

    id: str = Column(String(36), primary_key=True, default=_generate_uuid)
    filename: str = Column(String(255), nullable=False)
    upload_date: datetime = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    raw_text: str = Column(Text, nullable=True)

    # Extracted sections – stored as JSON strings
    skills: str = Column(Text, nullable=True)
    education: str = Column(Text, nullable=True)
    experience: str = Column(Text, nullable=True)
    projects: str = Column(Text, nullable=True)
    certifications: str = Column(Text, nullable=True)
    languages: str = Column(Text, nullable=True)
    frameworks: str = Column(Text, nullable=True)
    tools_used: str = Column(Text, nullable=True)

    summary: str = Column(Text, nullable=True)
    is_embedded: bool = Column(Boolean, default=False, nullable=False)

    # Relationships
    sessions = relationship(
        "InterviewSession", back_populates="resume", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Resume id={self.id!r} filename={self.filename!r}>"


# ── Interview Session ────────────────────────────────────────────────────────


class InterviewSession(Base):
    """A single interview session linked to a resume."""

    __tablename__ = "interview_sessions"

    id: str = Column(String(36), primary_key=True, default=_generate_uuid)
    resume_id: str = Column(
        String(36), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False
    )
    job_role: str = Column(String(100), nullable=False)
    difficulty: str = Column(String(20), nullable=False, default="MEDIUM")
    interview_type: str = Column(String(20), nullable=False, default="MIXED")
    status: str = Column(String(20), nullable=False, default="setup")

    start_time: datetime = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )
    end_time: datetime = Column(DateTime, nullable=True)

    overall_score: float = Column(Float, default=0.0, nullable=False)
    total_questions: int = Column(Integer, default=10, nullable=False)
    current_question: int = Column(Integer, default=0, nullable=False)

    # Relationships
    resume = relationship("Resume", back_populates="sessions")
    questions = relationship(
        "Question", back_populates="session", cascade="all, delete-orphan"
    )
    answers = relationship(
        "Answer", back_populates="session", cascade="all, delete-orphan"
    )
    evaluations = relationship(
        "Evaluation", back_populates="session", cascade="all, delete-orphan"
    )
    report = relationship(
        "Report", back_populates="session", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<InterviewSession id={self.id!r} role={self.job_role!r} "
            f"status={self.status!r}>"
        )


# ── Question ─────────────────────────────────────────────────────────────────


class Question(Base):
    """An individual interview question within a session."""

    __tablename__ = "questions"

    id: str = Column(String(36), primary_key=True, default=_generate_uuid)
    session_id: str = Column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_number: int = Column(Integer, nullable=False)
    question_text: str = Column(Text, nullable=False)
    question_type: str = Column(String(20), nullable=False)
    difficulty: str = Column(String(20), nullable=False)
    context_used: str = Column(Text, nullable=True)
    created_at: datetime = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    session = relationship("InterviewSession", back_populates="questions")
    answer = relationship(
        "Answer", back_populates="question", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<Question id={self.id!r} number={self.question_number} "
            f"type={self.question_type!r}>"
        )


# ── Answer ───────────────────────────────────────────────────────────────────


class Answer(Base):
    """A candidate's answer to an interview question."""

    __tablename__ = "answers"

    id: str = Column(String(36), primary_key=True, default=_generate_uuid)
    question_id: str = Column(
        String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    session_id: str = Column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    answer_text: str = Column(Text, nullable=False)
    submitted_at: datetime = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    question = relationship("Question", back_populates="answer")
    session = relationship("InterviewSession", back_populates="answers")
    evaluation = relationship(
        "Evaluation",
        back_populates="answer",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Answer id={self.id!r} question_id={self.question_id!r}>"


# ── Evaluation ───────────────────────────────────────────────────────────────


class Evaluation(Base):
    """Scoring and feedback for a single answer."""

    __tablename__ = "evaluations"

    id: str = Column(String(36), primary_key=True, default=_generate_uuid)
    answer_id: str = Column(
        String(36), ForeignKey("answers.id", ondelete="CASCADE"), nullable=False
    )
    session_id: str = Column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )

    # 8-dimension scores (0.0 – 10.0)
    technical_accuracy: float = Column(Float, default=0.0, nullable=False)
    communication: float = Column(Float, default=0.0, nullable=False)
    grammar: float = Column(Float, default=0.0, nullable=False)
    confidence: float = Column(Float, default=0.0, nullable=False)
    problem_solving: float = Column(Float, default=0.0, nullable=False)
    completeness: float = Column(Float, default=0.0, nullable=False)
    professionalism: float = Column(Float, default=0.0, nullable=False)
    star_method: float = Column(Float, default=0.0, nullable=False)

    overall_score: float = Column(Float, default=0.0, nullable=False)
    feedback: str = Column(Text, nullable=True)

    # JSON strings
    strengths: str = Column(Text, nullable=True)
    weaknesses: str = Column(Text, nullable=True)
    improved_answer: str = Column(Text, nullable=True)

    # Relationships
    answer = relationship("Answer", back_populates="evaluation")
    session = relationship("InterviewSession", back_populates="evaluations")

    def __repr__(self) -> str:
        return (
            f"<Evaluation id={self.id!r} overall={self.overall_score:.1f}>"
        )


# ── Report ───────────────────────────────────────────────────────────────────


class Report(Base):
    """Aggregated interview report for a completed session."""

    __tablename__ = "reports"

    id: str = Column(String(36), primary_key=True, default=_generate_uuid)
    session_id: str = Column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    overall_score: float = Column(Float, default=0.0, nullable=False)
    communication_score: float = Column(Float, default=0.0, nullable=False)
    technical_score: float = Column(Float, default=0.0, nullable=False)
    confidence_score: float = Column(Float, default=0.0, nullable=False)
    grammar_score: float = Column(Float, default=0.0, nullable=False)
    professionalism_score: float = Column(Float, default=0.0, nullable=False)

    # JSON strings
    strengths: str = Column(Text, nullable=True)
    weaknesses: str = Column(Text, nullable=True)
    learning_roadmap: str = Column(Text, nullable=True)
    recommended_topics: str = Column(Text, nullable=True)

    summary: str = Column(Text, nullable=True)
    pdf_path: str = Column(String(500), nullable=True)

    generated_at: datetime = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    session = relationship("InterviewSession", back_populates="report")

    def __repr__(self) -> str:
        return (
            f"<Report id={self.id!r} session={self.session_id!r} "
            f"score={self.overall_score:.1f}>"
        )
