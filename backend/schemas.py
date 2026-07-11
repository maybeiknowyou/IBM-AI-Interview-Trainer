"""
Pydantic schemas for the Interview Trainer Agent.

Includes enums, request models, and response models used by the FastAPI
endpoints and the Streamlit frontend.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════════════════
# Enums
# ═══════════════════════════════════════════════════════════════════════════


class JobRole(str, Enum):
    """Supported target job roles for interview preparation."""

    CYBERSECURITY_ANALYST = "Cybersecurity Analyst"
    SOC_ANALYST = "SOC Analyst"
    PENETRATION_TESTER = "Penetration Tester"
    PYTHON_DEVELOPER = "Python Developer"
    BACKEND_DEVELOPER = "Backend Developer"
    FRONTEND_DEVELOPER = "Frontend Developer"
    JAVA_DEVELOPER = "Java Developer"
    DATA_ANALYST = "Data Analyst"
    ML_ENGINEER = "ML Engineer"
    CLOUD_ENGINEER = "Cloud Engineer"
    NETWORK_ENGINEER = "Network Engineer"


class Difficulty(str, Enum):
    """Difficulty levels for interview questions."""

    EASY = "Easy"
    MEDIUM = "Medium"
    HARD = "Hard"


class InterviewType(str, Enum):
    """Types of interviews available."""

    HR = "HR"
    TECHNICAL = "Technical"
    MIXED = "Mixed"


class SessionStatus(str, Enum):
    """Lifecycle status of an interview session."""

    SETUP = "setup"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


# ═══════════════════════════════════════════════════════════════════════════
# Request Schemas
# ═══════════════════════════════════════════════════════════════════════════


class InterviewSetupRequest(BaseModel):
    """Payload for creating a new interview session."""

    resume_id: str = Field(
        ..., description="UUID of the previously uploaded resume."
    )
    job_role: JobRole = Field(
        ..., description="Target job role for the interview."
    )
    difficulty: Difficulty = Field(
        default=Difficulty.MEDIUM,
        description="Difficulty level for the questions.",
    )
    interview_type: InterviewType = Field(
        default=InterviewType.MIXED,
        description="Type of interview (HR, Technical, or Mixed).",
    )
    num_questions: int = Field(
        default=10,
        ge=1,
        le=30,
        description="Number of questions in the interview (1-30).",
    )


class AnswerSubmitRequest(BaseModel):
    """Payload for submitting an answer to a question."""

    question_id: str = Field(
        ..., description="UUID of the question being answered."
    )
    answer_text: str = Field(
        ...,
        min_length=1,
        max_length=5000,
        description="The candidate's answer text.",
    )


# ═══════════════════════════════════════════════════════════════════════════
# Response Schemas
# ═══════════════════════════════════════════════════════════════════════════


class ResumeUploadResponse(BaseModel):
    """Response after a resume has been uploaded and parsed."""

    id: str = Field(..., description="UUID of the uploaded resume.")
    filename: str = Field(..., description="Original filename.")
    upload_date: datetime = Field(..., description="Timestamp of upload.")
    summary: Optional[str] = Field(
        None, description="AI-generated summary of the resume."
    )
    skills: Optional[List[str]] = Field(
        None, description="Extracted skills."
    )
    message: str = Field(
        default="Resume uploaded and parsed successfully.",
        description="Status message.",
    )

    class Config:
        from_attributes = True


class ResumeResponse(BaseModel):
    """Lightweight resume listing item."""

    id: str
    filename: str
    upload_date: datetime
    summary: Optional[str] = None
    is_embedded: bool = False

    class Config:
        from_attributes = True


class ResumeDetailResponse(BaseModel):
    """Full resume detail including all parsed sections."""

    id: str
    filename: str
    upload_date: datetime
    raw_text: Optional[str] = None
    skills: Optional[List[str]] = None
    education: Optional[List[str]] = None
    experience: Optional[List[str]] = None
    projects: Optional[List[str]] = None
    certifications: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    frameworks: Optional[List[str]] = None
    tools_used: Optional[List[str]] = None
    summary: Optional[str] = None
    is_embedded: bool = False

    class Config:
        from_attributes = True


class InterviewSessionResponse(BaseModel):
    """Response representing the state of an interview session."""

    id: str
    resume_id: str
    job_role: str
    difficulty: str
    interview_type: str
    status: str
    start_time: datetime
    end_time: Optional[datetime] = None
    overall_score: float = 0.0
    total_questions: int = 10
    current_question: int = 0

    class Config:
        from_attributes = True


class QuestionResponse(BaseModel):
    """A generated interview question."""

    id: str = Field(..., description="UUID of the question.")
    session_id: str = Field(..., description="UUID of the parent session.")
    question_number: int = Field(..., description="Ordinal position.")
    question_text: str = Field(..., description="The interview question.")
    question_type: str = Field(..., description="HR or Technical.")
    difficulty: str = Field(..., description="Easy, Medium, or Hard.")
    tip: Optional[str] = Field(
        None, description="Optional tip for answering this question."
    )

    class Config:
        from_attributes = True


class EvaluationResponse(BaseModel):
    """Evaluation scores and feedback for a single answer."""

    id: str
    answer_id: str
    session_id: str
    technical_accuracy: float = Field(
        ..., ge=0, le=10, description="Technical accuracy score."
    )
    communication: float = Field(
        ..., ge=0, le=10, description="Communication score."
    )
    grammar: float = Field(
        ..., ge=0, le=10, description="Grammar score."
    )
    confidence: float = Field(
        ..., ge=0, le=10, description="Confidence score."
    )
    problem_solving: float = Field(
        ..., ge=0, le=10, description="Problem-solving score."
    )
    completeness: float = Field(
        ..., ge=0, le=10, description="Completeness score."
    )
    professionalism: float = Field(
        ..., ge=0, le=10, description="Professionalism score."
    )
    star_method: float = Field(
        ..., ge=0, le=10, description="STAR method score."
    )
    overall_score: float = Field(
        ..., ge=0, le=10, description="Weighted overall score."
    )
    feedback: Optional[str] = Field(None, description="Detailed feedback.")
    strengths: Optional[List[str]] = Field(
        None, description="Identified strengths."
    )
    weaknesses: Optional[List[str]] = Field(
        None, description="Identified weaknesses."
    )
    improved_answer: Optional[str] = Field(
        None, description="Example improved answer."
    )

    class Config:
        from_attributes = True


class FeedbackResponse(BaseModel):
    """Extended feedback including improvement suggestions."""

    strengths: List[str] = Field(
        default_factory=list, description="What the candidate did well."
    )
    improvements: List[str] = Field(
        default_factory=list, description="Areas for improvement."
    )
    suggestions: List[str] = Field(
        default_factory=list, description="Actionable improvement suggestions."
    )
    improved_answer: Optional[str] = Field(
        None, description="Example of a stronger answer."
    )
    encouragement: Optional[str] = Field(
        None, description="Motivational closing remark."
    )


class ReportResponse(BaseModel):
    """Aggregated report for a completed interview session."""

    id: str
    session_id: str
    overall_score: float
    communication_score: float
    technical_score: float
    confidence_score: float
    grammar_score: float
    professionalism_score: float
    strengths: Optional[List[str]] = None
    weaknesses: Optional[List[str]] = None
    learning_roadmap: Optional[List[dict]] = None
    recommended_topics: Optional[List[str]] = None
    summary: Optional[str] = None
    pdf_path: Optional[str] = None
    generated_at: datetime

    class Config:
        from_attributes = True


class DashboardStatsResponse(BaseModel):
    """High-level statistics for the dashboard view."""

    total_resumes: int = Field(
        0, description="Total number of uploaded resumes."
    )
    total_sessions: int = Field(
        0, description="Total interview sessions created."
    )
    completed_sessions: int = Field(
        0, description="Sessions that have been completed."
    )
    average_score: float = Field(
        0.0, description="Average overall score across completed sessions."
    )
    total_questions_answered: int = Field(
        0, description="Total number of questions answered."
    )
    top_job_role: Optional[str] = Field(
        None, description="Most frequently practised job role."
    )
    recent_sessions: List[InterviewSessionResponse] = Field(
        default_factory=list,
        description="Most recent interview sessions (up to 5).",
    )
