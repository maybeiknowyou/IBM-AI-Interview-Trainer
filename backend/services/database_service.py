"""
Database Service - Centralised Data Access Layer

Provides CRUD operations for every domain model (Resume, InterviewSession,
Question, Answer, Evaluation, Report) via SQLAlchemy.

All public methods acquire their own session and handle commits / rollbacks
so callers never need to manage transactions directly.
"""

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, desc
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import (
    Resume,
    InterviewSession,
    Question,
    Answer,
    Evaluation,
    Report,
)
from backend.services.logger import get_logger
from backend.services.utils import generate_uuid

logger = get_logger(__name__)


class DatabaseService:
    """High-level data-access service backed by SQLAlchemy."""

    def __init__(self) -> None:
        logger.info("DatabaseService initialised.")

    # ==================================================================
    # Session helper
    # ==================================================================

    @staticmethod
    def _get_session() -> Session:
        """Create and return a new SQLAlchemy session."""
        return SessionLocal()

    # ==================================================================
    # Model → dict conversion
    # ==================================================================

    @staticmethod
    def _to_dict(instance: Any) -> dict[str, Any]:
        """Convert a SQLAlchemy model instance to a plain dict.

        Handles datetime serialisation and JSON-encoded string fields.
        """
        if instance is None:
            return {}

        data: dict[str, Any] = {}
        for column in instance.__table__.columns:
            value = getattr(instance, column.name, None)
            # Serialise datetimes to ISO strings for transport
            if isinstance(value, datetime):
                data[column.name] = value.isoformat()
            else:
                data[column.name] = value

        # Parse any JSON-encoded text columns into native Python objects
        for field in ("skills", "education", "experience", "projects",
                      "certifications", "languages", "frameworks", "tools_used",
                      "strengths", "weaknesses", "learning_roadmap",
                      "recommended_topics"):
            if field in data and isinstance(data[field], str):
                try:
                    data[field] = json.loads(data[field])
                except (json.JSONDecodeError, ValueError):
                    pass  # leave as-is
        model_name = instance.__class__.__name__
        if model_name == "Resume":
            data["uploaded_at"] = data.get("upload_date")
            data["parsed_data"] = {
                "raw_text": data.get("raw_text", ""),
                "skills": data.get("skills") or [],
                "education": data.get("education") or [],
                "experience": data.get("experience") or [],
                "projects": data.get("projects") or [],
                "certifications": data.get("certifications") or [],
                "programming_languages": data.get("languages") or [],
                "frameworks": data.get("frameworks") or [],
                "tools": data.get("tools_used") or [],
                "summary": data.get("summary", ""),
            }
        elif model_name == "InterviewSession":
            data["started_at"] = data.get("start_time")
            data["completed_at"] = data.get("end_time")
            data["num_questions"] = data.get("total_questions", 0)
        elif model_name == "Report":
            data["report_data"] = {
                "overall_score": data.get("overall_score", 0.0),
                "communication_score": data.get("communication_score", 0.0),
                "technical_score": data.get("technical_score", 0.0),
                "confidence_score": data.get("confidence_score", 0.0),
                "grammar_score": data.get("grammar_score", 0.0),
                "professionalism_score": data.get("professionalism_score", 0.0),
                "strengths": data.get("strengths") or [],
                "weaknesses": data.get("weaknesses") or [],
                "learning_roadmap": data.get("learning_roadmap") or [],
                "recommended_topics": data.get("recommended_topics") or [],
                "summary": data.get("summary", ""),
                "pdf_path": data.get("pdf_path", ""),
                "generated_at": data.get("generated_at"),
            }
        return data

    @staticmethod
    def _encode_json_fields(data: dict[str, Any]) -> dict[str, Any]:
        """Encode list/dict values as JSON strings for storage."""
        encoded = dict(data)
        for key, value in encoded.items():
            if isinstance(value, (list, dict)):
                encoded[key] = json.dumps(value)
        return encoded

    # ==================================================================
    # Resume CRUD
    # ==================================================================

    def save_resume(self, resume_data: dict[str, Any]) -> str:
        """Persist a new resume record; returns its ID."""
        session = self._get_session()
        try:
            resume_id = resume_data.get("id") or generate_uuid()
            safe = self._encode_json_fields(resume_data)
            resume = Resume(id=resume_id, **{
                k: v for k, v in safe.items() if k != "id" and hasattr(Resume, k)
            })
            session.add(resume)
            session.commit()
            logger.info("Resume '%s' saved.", resume_id)
            return resume_id
        except Exception:
            session.rollback()
            logger.exception("Failed to save resume.")
            raise
        finally:
            session.close()

    def create_resume(self, resume_data: dict[str, Any]) -> str:
        """Compatibility alias for API routes."""
        return self.save_resume(resume_data)

    def get_resume(self, resume_id: str) -> dict[str, Any] | None:
        """Fetch a single resume by ID."""
        session = self._get_session()
        try:
            resume = session.query(Resume).filter(Resume.id == resume_id).first()
            return self._to_dict(resume) if resume else None
        except Exception:
            logger.exception("Failed to fetch resume '%s'.", resume_id)
            return None
        finally:
            session.close()

    def get_all_resumes(self) -> list[dict[str, Any]]:
        """Return all resumes ordered by upload date descending."""
        session = self._get_session()
        try:
            resumes = session.query(Resume).order_by(desc(Resume.upload_date)).all()
            return [self._to_dict(r) for r in resumes]
        except Exception:
            logger.exception("Failed to fetch resumes.")
            return []
        finally:
            session.close()

    def delete_resume(self, resume_id: str) -> bool:
        """Delete a resume and all cascade-related sessions."""
        db = self._get_session()
        try:
            deleted = db.query(Resume).filter(Resume.id == resume_id).delete(
                synchronize_session="fetch"
            )
            db.commit()
            return bool(deleted)
        except Exception:
            db.rollback()
            logger.exception("Failed to delete resume '%s'.", resume_id)
            return False
        finally:
            db.close()

    # ==================================================================
    # InterviewSession CRUD
    # ==================================================================

    def create_session(self, session_data: dict[str, Any]) -> str:
        """Create a new interview session; returns its ID."""
        db = self._get_session()
        try:
            session_id = session_data.get("id") or generate_uuid()
            interview = InterviewSession(id=session_id, **{
                k: v for k, v in session_data.items()
                if k != "id" and hasattr(InterviewSession, k)
            })
            db.add(interview)
            db.commit()
            logger.info("Session '%s' created.", session_id)
            return session_id
        except Exception:
            db.rollback()
            logger.exception("Failed to create session.")
            raise
        finally:
            db.close()

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Fetch a single interview session by ID."""
        db = self._get_session()
        try:
            record = db.query(InterviewSession).filter(InterviewSession.id == session_id).first()
            return self._to_dict(record) if record else None
        except Exception:
            logger.exception("Failed to fetch session '%s'.", session_id)
            return None
        finally:
            db.close()

    def get_interview_session(self, session_id: str) -> dict[str, Any] | None:
        """Compatibility alias for API routes."""
        return self.get_session(session_id)

    def update_session(self, session_id: str, data: dict[str, Any]) -> bool:
        """Update fields on an existing session. Returns True on success."""
        db = self._get_session()
        try:
            record = db.query(InterviewSession).filter(InterviewSession.id == session_id).first()
            if not record:
                logger.warning("Session '%s' not found for update.", session_id)
                return False
            for key, value in data.items():
                if hasattr(record, key):
                    setattr(record, key, value)
            db.commit()
            logger.debug("Session '%s' updated with keys: %s", session_id, list(data.keys()))
            return True
        except Exception:
            db.rollback()
            logger.exception("Failed to update session '%s'.", session_id)
            return False
        finally:
            db.close()

    def get_all_sessions(self) -> list[dict[str, Any]]:
        """Return all interview sessions ordered by start_time descending."""
        db = self._get_session()
        try:
            sessions = db.query(InterviewSession).order_by(desc(InterviewSession.start_time)).all()
            return [self._to_dict(s) for s in sessions]
        except Exception:
            logger.exception("Failed to fetch sessions.")
            return []
        finally:
            db.close()

    def get_all_interview_sessions(
        self,
        status: str | None = None,
        job_role: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Return interview sessions with optional filters and pagination."""
        db = self._get_session()
        try:
            query = db.query(InterviewSession)
            if status:
                query = query.filter(InterviewSession.status == status)
            if job_role:
                query = query.filter(InterviewSession.job_role == job_role)
            records = (
                query.order_by(desc(InterviewSession.start_time))
                .offset(offset)
                .limit(limit)
                .all()
            )
            return [self._to_dict(record) for record in records]
        except Exception:
            logger.exception("Failed to fetch filtered interview sessions.")
            return []
        finally:
            db.close()

    def count_interview_sessions(
        self,
        status: str | None = None,
        job_role: str | None = None,
    ) -> int:
        """Count interview sessions with optional filters."""
        db = self._get_session()
        try:
            query = db.query(func.count(InterviewSession.id))
            if status:
                query = query.filter(InterviewSession.status == status)
            if job_role:
                query = query.filter(InterviewSession.job_role == job_role)
            return int(query.scalar() or 0)
        except Exception:
            logger.exception("Failed to count interview sessions.")
            return 0
        finally:
            db.close()

    def delete_session(self, session_id: str) -> bool:
        """Delete a session and all related records (cascade). Returns True on success."""
        db = self._get_session()
        try:
            # Delete related records first (in case no cascade configured)
            db.query(Report).filter(Report.session_id == session_id).delete(synchronize_session="fetch")
            # Evaluations and Answers reference questions, delete evaluations first
            db.query(Evaluation).filter(Evaluation.session_id == session_id).delete(synchronize_session="fetch")
            # Get question IDs to delete associated answers
            question_ids = [
                q.id for q in db.query(Question.id).filter(Question.session_id == session_id).all()
            ]
            if question_ids:
                db.query(Answer).filter(Answer.question_id.in_(question_ids)).delete(synchronize_session="fetch")
            db.query(Question).filter(Question.session_id == session_id).delete(synchronize_session="fetch")
            # Delete session itself
            deleted = db.query(InterviewSession).filter(InterviewSession.id == session_id).delete(synchronize_session="fetch")
            db.commit()
            if deleted:
                logger.info("Session '%s' and related records deleted.", session_id)
                return True
            logger.warning("Session '%s' not found for deletion.", session_id)
            return False
        except Exception:
            db.rollback()
            logger.exception("Failed to delete session '%s'.", session_id)
            return False
        finally:
            db.close()

    def delete_interview_session(self, session_id: str) -> bool:
        """Compatibility alias for API routes."""
        return self.delete_session(session_id)

    # ==================================================================
    # Question CRUD
    # ==================================================================

    def save_question(self, question_data: dict[str, Any]) -> str:
        """Persist a question record; returns its ID."""
        db = self._get_session()
        try:
            question_id = question_data.get("id") or generate_uuid()
            safe = self._encode_json_fields(question_data)
            question = Question(id=question_id, **{
                k: v for k, v in safe.items() if k != "id" and hasattr(Question, k)
            })
            db.add(question)
            db.commit()
            logger.debug("Question '%s' saved.", question_id)
            return question_id
        except Exception:
            db.rollback()
            logger.exception("Failed to save question.")
            raise
        finally:
            db.close()

    def get_question(self, question_id: str) -> dict[str, Any] | None:
        """Fetch a single question by ID."""
        db = self._get_session()
        try:
            record = db.query(Question).filter(Question.id == question_id).first()
            return self._to_dict(record) if record else None
        except Exception:
            logger.exception("Failed to fetch question '%s'.", question_id)
            return None
        finally:
            db.close()

    def get_session_questions(self, session_id: str) -> list[dict[str, Any]]:
        """Return all questions for a session ordered by question_number."""
        db = self._get_session()
        try:
            questions = (
                db.query(Question)
                .filter(Question.session_id == session_id)
                .order_by(Question.question_number)
                .all()
            )
            return [self._to_dict(q) for q in questions]
        except Exception:
            logger.exception("Failed to fetch questions for session '%s'.", session_id)
            return []
        finally:
            db.close()

    # ==================================================================
    # Answer CRUD
    # ==================================================================

    def save_answer(self, answer_data: dict[str, Any]) -> str:
        """Persist an answer record; returns its ID."""
        db = self._get_session()
        try:
            answer_id = answer_data.get("id") or generate_uuid()
            answer = Answer(id=answer_id, **{
                k: v for k, v in answer_data.items()
                if k != "id" and hasattr(Answer, k)
            })
            db.add(answer)
            db.commit()
            logger.debug("Answer '%s' saved.", answer_id)
            return answer_id
        except Exception:
            db.rollback()
            logger.exception("Failed to save answer.")
            raise
        finally:
            db.close()

    def get_answer(self, answer_id: str) -> dict[str, Any] | None:
        """Fetch a single answer by ID."""
        db = self._get_session()
        try:
            record = db.query(Answer).filter(Answer.id == answer_id).first()
            return self._to_dict(record) if record else None
        except Exception:
            logger.exception("Failed to fetch answer '%s'.", answer_id)
            return None
        finally:
            db.close()

    def get_session_answers(self, session_id: str) -> list[dict[str, Any]]:
        """Return all answers for a session ordered by submit time."""
        db = self._get_session()
        try:
            answers = (
                db.query(Answer)
                .filter(Answer.session_id == session_id)
                .order_by(Answer.submitted_at)
                .all()
            )
            return [self._to_dict(answer) for answer in answers]
        except Exception:
            logger.exception("Failed to fetch answers for session '%s'.", session_id)
            return []
        finally:
            db.close()

    # ==================================================================
    # Evaluation CRUD
    # ==================================================================

    def save_evaluation(self, evaluation_data: dict[str, Any]) -> str:
        """Persist an evaluation record; returns its ID."""
        db = self._get_session()
        try:
            eval_id = evaluation_data.get("id") or generate_uuid()
            safe = self._encode_json_fields(evaluation_data)
            evaluation = Evaluation(id=eval_id, **{
                k: v for k, v in safe.items()
                if k != "id" and hasattr(Evaluation, k)
            })
            db.add(evaluation)
            db.commit()
            logger.debug("Evaluation '%s' saved.", eval_id)
            return eval_id
        except Exception:
            db.rollback()
            logger.exception("Failed to save evaluation.")
            raise
        finally:
            db.close()

    def get_session_evaluations(self, session_id: str) -> list[dict[str, Any]]:
        """Return all evaluations for a session."""
        db = self._get_session()
        try:
            evaluations = (
                db.query(Evaluation)
                .filter(Evaluation.session_id == session_id)
                .all()
            )
            return [self._to_dict(e) for e in evaluations]
        except Exception:
            logger.exception("Failed to fetch evaluations for session '%s'.", session_id)
            return []
        finally:
            db.close()

    # ==================================================================
    # Report CRUD
    # ==================================================================

    def save_report(self, report_data: dict[str, Any]) -> str:
        """Persist a report record; returns its ID."""
        db = self._get_session()
        try:
            report_id = report_data.get("id") or generate_uuid()
            safe = self._encode_json_fields(report_data)
            report = Report(id=report_id, **{
                k: v for k, v in safe.items()
                if k != "id" and hasattr(Report, k)
            })
            db.add(report)
            db.commit()
            logger.info("Report '%s' saved.", report_id)
            return report_id
        except Exception:
            db.rollback()
            logger.exception("Failed to save report.")
            raise
        finally:
            db.close()

    def get_report(self, session_id: str) -> dict[str, Any] | None:
        """Fetch the report for a given session ID."""
        db = self._get_session()
        try:
            record = db.query(Report).filter(Report.session_id == session_id).first()
            return self._to_dict(record) if record else None
        except Exception:
            logger.exception("Failed to fetch report for session '%s'.", session_id)
            return None
        finally:
            db.close()

    def get_report_by_id(self, report_id: str) -> dict[str, Any] | None:
        """Fetch a report by its own ID."""
        db = self._get_session()
        try:
            record = db.query(Report).filter(Report.id == report_id).first()
            return self._to_dict(record) if record else None
        except Exception:
            logger.exception("Failed to fetch report '%s'.", report_id)
            return None
        finally:
            db.close()

    def update_report_pdf_path(self, session_id: str, pdf_path: str) -> bool:
        """Update the generated PDF path for a session report."""
        db = self._get_session()
        try:
            record = db.query(Report).filter(Report.session_id == session_id).first()
            if not record:
                return False
            record.pdf_path = pdf_path
            db.commit()
            return True
        except Exception:
            db.rollback()
            logger.exception("Failed to update PDF path for session '%s'.", session_id)
            return False
        finally:
            db.close()

    # ==================================================================
    # Dashboard / Analytics
    # ==================================================================

    def get_dashboard_stats(self) -> dict[str, Any]:
        """Aggregate statistics for the dashboard.

        Returns:
            dict with ``total_interviews``, ``completed_interviews``,
            ``avg_score``, ``total_resumes``, ``recent_sessions`` (last 5).
        """
        db = self._get_session()
        try:
            total_interviews: int = db.query(func.count(InterviewSession.id)).scalar() or 0
            completed_interviews: int = (
                db.query(func.count(InterviewSession.id))
                .filter(InterviewSession.status == "completed")
                .scalar() or 0
            )
            avg_score_raw = (
                db.query(func.avg(InterviewSession.overall_score))
                .filter(
                    InterviewSession.status == "completed",
                    InterviewSession.overall_score.isnot(None),
                )
                .scalar()
            )
            avg_score: float = round(float(avg_score_raw), 2) if avg_score_raw else 0.0
            total_resumes: int = db.query(func.count(Resume.id)).scalar() or 0

            recent_records = (
                db.query(InterviewSession)
                .order_by(desc(InterviewSession.start_time))
                .limit(5)
                .all()
            )
            recent_sessions = [self._to_dict(s) for s in recent_records]

            in_progress_interviews = max(total_interviews - completed_interviews, 0)
            evaluations = db.query(Evaluation.overall_score).all()
            score_values = [float(score) for (score,) in evaluations if score is not None]
            highest_score = max(score_values) if score_values else 0.0
            lowest_score = min(score_values) if score_values else 0.0

            role_distribution = {
                role: count
                for role, count in db.query(
                    InterviewSession.job_role,
                    func.count(InterviewSession.id),
                )
                .group_by(InterviewSession.job_role)
                .all()
                if role
            }
            difficulty_distribution = {
                difficulty: count
                for difficulty, count in db.query(
                    InterviewSession.difficulty,
                    func.count(InterviewSession.id),
                )
                .group_by(InterviewSession.difficulty)
                .all()
                if difficulty
            }
            score_distribution = {
                "0-3": len([s for s in score_values if s < 3]),
                "3-5": len([s for s in score_values if 3 <= s < 5]),
                "5-7": len([s for s in score_values if 5 <= s < 7]),
                "7-9": len([s for s in score_values if 7 <= s < 9]),
                "9-10": len([s for s in score_values if s >= 9]),
            }

            return {
                "total_interviews": total_interviews,
                "completed_interviews": completed_interviews,
                "in_progress_interviews": in_progress_interviews,
                "average_score": avg_score,
                "avg_score": avg_score,
                "total_resumes": total_resumes,
                "total_questions_answered": db.query(func.count(Answer.id)).scalar() or 0,
                "highest_score": highest_score,
                "lowest_score": lowest_score,
                "recent_interviews": recent_sessions,
                "recent_sessions": recent_sessions,
                "score_distribution": score_distribution,
                "role_distribution": role_distribution,
                "difficulty_distribution": difficulty_distribution,
            }
        except Exception:
            logger.exception("Failed to compute dashboard stats.")
            return {
                "total_interviews": 0,
                "completed_interviews": 0,
                "in_progress_interviews": 0,
                "average_score": 0.0,
                "avg_score": 0.0,
                "total_resumes": 0,
                "total_questions_answered": 0,
                "highest_score": 0.0,
                "lowest_score": 0.0,
                "recent_interviews": [],
                "recent_sessions": [],
                "score_distribution": {},
                "role_distribution": {},
                "difficulty_distribution": {},
            }
        finally:
            db.close()
