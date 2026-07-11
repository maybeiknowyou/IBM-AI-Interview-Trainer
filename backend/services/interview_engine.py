"""
Interview Engine - Core Interview Orchestration

Manages the complete interview lifecycle:
  1. Start a new interview session
  2. Serve questions one at a time
  3. Accept answers, evaluate them, and return feedback
  4. Complete the session with aggregated report + PDF generation
"""

from datetime import datetime, timezone
from typing import Any

from backend.services.granite_service import GraniteService
from backend.services.evaluation_engine import EvaluationEngine
from backend.services.feedback_engine import FeedbackEngine
from backend.services.database_service import DatabaseService
from backend.services.logger import get_logger
from backend.services.utils import generate_uuid, format_timestamp
from backend.config import get_settings

logger = get_logger(__name__)
settings = get_settings()

# Type aliases for readability
QuestionGenerator = Any  # backend.services.question_generator.QuestionGenerator
RAGService = Any         # backend.services.rag_service.RAGService


class InterviewEngine:
    """Orchestrates the full interview flow from start to report generation."""

    def __init__(
        self,
        granite_service: GraniteService,
        question_generator: QuestionGenerator,
        evaluation_engine: EvaluationEngine,
        feedback_engine: FeedbackEngine,
        rag_service: RAGService,
        database_service: DatabaseService,
    ) -> None:
        self.granite = granite_service
        self.question_generator = question_generator
        self.evaluation_engine = evaluation_engine
        self.feedback_engine = feedback_engine
        self.rag_service = rag_service
        self.db = database_service
        logger.info("InterviewEngine initialised.")

    # ------------------------------------------------------------------
    # 1. Start Interview
    # ------------------------------------------------------------------

    def start_interview(
        self,
        resume_id: str,
        job_role: str,
        difficulty: str = "medium",
        interview_type: str = "technical",
        num_questions: int = 10,
    ) -> dict[str, Any]:
        """Create a new interview session and serve the first question.

        Args:
            resume_id: ID of the uploaded resume to base questions on.
            job_role: Target job role (e.g. "Backend Engineer").
            difficulty: One of easy / medium / hard.
            interview_type: One of technical / behavioral / mixed.
            num_questions: Total questions for this session.

        Returns:
            dict with ``session_id``, ``job_role``, ``difficulty``,
            ``interview_type``, ``total_questions``, ``current_question``,
            and ``question`` (first question dict).
        """
        logger.info(
            "Starting interview: resume=%s, role=%s, difficulty=%s, type=%s, questions=%d",
            resume_id,
            job_role,
            difficulty,
            interview_type,
            num_questions,
        )

        # Validate resume exists
        resume = self.db.get_resume(resume_id)
        if not resume:
            logger.error("Resume '%s' not found.", resume_id)
            raise ValueError(f"Resume with ID '{resume_id}' not found.")

        # Create session record
        session_id = generate_uuid()
        now = datetime.now(timezone.utc)
        session_data: dict[str, Any] = {
            "id": session_id,
            "resume_id": resume_id,
            "job_role": job_role,
            "difficulty": difficulty,
            "interview_type": interview_type,
            "status": "in_progress",
            "start_time": now,
            "total_questions": num_questions,
            "current_question": 0,
        }
        self.db.create_session(session_data)
        logger.info("Session '%s' created.", session_id)

        # Generate and persist the first question
        first_question = self._generate_and_save_question(
            session_id=session_id,
            resume=resume,
            job_role=job_role,
            difficulty=difficulty,
            interview_type=interview_type,
            question_number=1,
            previous_questions=[],
        )

        return {
            "session_id": session_id,
            "job_role": job_role,
            "difficulty": difficulty,
            "interview_type": interview_type,
            "total_questions": num_questions,
            "current_question": 1,
            "question": first_question,
            "status": "in_progress",
        }

    # ------------------------------------------------------------------
    # 2. Get Next Question
    # ------------------------------------------------------------------

    def get_next_question(self, session_id: str) -> dict[str, Any]:
        """Serve the next question for an ongoing session.

        Returns:
            dict with ``question_id``, ``question_number``, ``question_text``,
            ``question_type``, ``difficulty``, and ``is_last``.
            If the session is already complete, returns a status message.
        """
        session = self._get_session_or_raise(session_id)
        current = session.get("current_question", 0)
        total = session.get("total_questions", settings.NUM_QUESTIONS)

        if current >= total:
            logger.info("Session '%s' has no more questions (current=%d, total=%d).", session_id, current, total)
            return {"status": "completed", "message": "All questions have been answered."}

        next_number = current + 1
        resume = self.db.get_resume(session["resume_id"])
        previous_questions = self.db.get_session_questions(session_id)
        previous_texts = [q.get("question_text", "") for q in previous_questions]

        question = self._generate_and_save_question(
            session_id=session_id,
            resume=resume or {},
            job_role=session["job_role"],
            difficulty=session.get("difficulty", "medium"),
            interview_type=session.get("interview_type", "technical"),
            question_number=next_number,
            previous_questions=previous_texts,
        )

        return question

    # ------------------------------------------------------------------
    # 3. Submit Answer
    # ------------------------------------------------------------------

    def submit_answer(
        self,
        session_id: str,
        question_id: str,
        answer_text: str,
    ) -> dict[str, Any]:
        """Accept an answer, evaluate it, generate feedback, and return results.

        Returns:
            dict with ``evaluation``, ``feedback``, ``has_next_question``,
            and ``session_progress``.
        """
        logger.info("Answer submitted for session='%s', question='%s'.", session_id, question_id)

        session = self._get_session_or_raise(session_id)

        # Retrieve the question record
        question_record = self.db.get_question(question_id)
        if not question_record:
            raise ValueError(f"Question '{question_id}' not found.")

        question_text: str = question_record.get("question_text", "")
        context_used: str = question_record.get("context_used", "")

        # Persist answer
        answer_id = self.db.save_answer({
            "id": generate_uuid(),
            "question_id": question_id,
            "session_id": session_id,
            "answer_text": answer_text,
            "submitted_at": datetime.now(timezone.utc),
        })
        logger.debug("Answer '%s' saved.", answer_id)

        # Evaluate
        evaluation = self.evaluation_engine.evaluate(
            question=question_text,
            answer=answer_text,
            job_role=session["job_role"],
            context=context_used,
        )

        # Generate feedback
        feedback = self.feedback_engine.generate_feedback(
            question=question_text,
            answer=answer_text,
            evaluation=evaluation,
            job_role=session["job_role"],
        )

        # Persist evaluation
        eval_id = self.db.save_evaluation({
            "id": generate_uuid(),
            "answer_id": answer_id,
            "session_id": session_id,
            "technical_accuracy": evaluation.get("technical_accuracy", 5.0),
            "communication": evaluation.get("communication", 5.0),
            "grammar": evaluation.get("grammar", 5.0),
            "confidence": evaluation.get("confidence", 5.0),
            "problem_solving": evaluation.get("problem_solving", 5.0),
            "completeness": evaluation.get("completeness", 5.0),
            "professionalism": evaluation.get("professionalism", 5.0),
            "star_method": evaluation.get("star_method", 5.0),
            "overall_score": evaluation.get("overall_score", 5.0),
            "feedback": evaluation.get("feedback", ""),
            "strengths": evaluation.get("strengths", []),
            "weaknesses": evaluation.get("weaknesses", []),
            "improved_answer": feedback.get("improved_answer", ""),
        })
        logger.debug("Evaluation '%s' saved.", eval_id)

        # Session progress
        current = session.get("current_question", 0)
        total = session.get("total_questions", settings.NUM_QUESTIONS)
        has_next = current < total

        return {
            "evaluation": evaluation,
            "feedback": feedback,
            "has_next_question": has_next,
            "session_progress": {
                "current_question": current,
                "total_questions": total,
                "completion_pct": round((current / total) * 100, 1) if total else 0,
            },
        }

    # ------------------------------------------------------------------
    # 4. Complete Interview
    # ------------------------------------------------------------------

    def complete_interview(self, session_id: str) -> dict[str, Any]:
        """Finalise an interview session: aggregate scores, generate summary,
        recommendations, save report, produce PDF, and update session status.

        Returns:
            dict with ``report_id``, ``overall_score``, ``dimension_scores``,
            ``strengths``, ``weaknesses``, ``learning_roadmap``,
            ``recommended_topics``, ``summary``, ``pdf_path``.
        """
        logger.info("Completing interview session '%s'.", session_id)
        session = self._get_session_or_raise(session_id)
        evaluations = self.db.get_session_evaluations(session_id)
        questions = self.db.get_session_questions(session_id)

        if not evaluations:
            logger.warning("No evaluations found for session '%s'.", session_id)

        # --- Aggregate dimension scores -----------------------------------
        dimension_scores = self._aggregate_dimension_scores(evaluations)
        overall_score = self._weighted_overall(dimension_scores)

        # --- Collect strengths / weaknesses across all evaluations ---------
        all_strengths: list[str] = []
        all_weaknesses: list[str] = []
        for ev in evaluations:
            s = ev.get("strengths", [])
            w = ev.get("weaknesses", [])
            if isinstance(s, list):
                all_strengths.extend(s)
            elif isinstance(s, str) and s:
                all_strengths.append(s)
            if isinstance(w, list):
                all_weaknesses.extend(w)
            elif isinstance(w, str) and w:
                all_weaknesses.append(w)
        # Deduplicate while preserving order
        all_strengths = list(dict.fromkeys(all_strengths))
        all_weaknesses = list(dict.fromkeys(all_weaknesses))

        # --- Generate summary & recommendations via Granite ----------------
        session_data_for_ai: dict[str, Any] = {
            "job_role": session.get("job_role", ""),
            "difficulty": session.get("difficulty", ""),
            "interview_type": session.get("interview_type", ""),
            "total_questions": session.get("total_questions", 0),
            "overall_score": overall_score,
            "dimension_scores": dimension_scores,
            "strengths": all_strengths,
            "weaknesses": all_weaknesses,
        }

        summary_data = self._generate_summary_safe(session_data_for_ai)
        recommendations_data = self._generate_recommendations_safe(session_data_for_ai)

        # --- Prepare report data -------------------------------------------
        now = datetime.now(timezone.utc)
        report_id = generate_uuid()
        report_data: dict[str, Any] = {
            "id": report_id,
            "session_id": session_id,
            "overall_score": overall_score,
            "communication_score": dimension_scores.get("communication", 5.0),
            "technical_score": dimension_scores.get("technical_accuracy", 5.0),
            "confidence_score": dimension_scores.get("confidence", 5.0),
            "grammar_score": dimension_scores.get("grammar", 5.0),
            "professionalism_score": dimension_scores.get("professionalism", 5.0),
            "strengths": all_strengths,
            "weaknesses": all_weaknesses,
            "learning_roadmap": recommendations_data.get("learning_roadmap", []),
            "recommended_topics": recommendations_data.get("recommended_topics", []),
            "summary": summary_data.get("summary", ""),
            "generated_at": now,
        }

        # --- Generate PDF --------------------------------------------------
        pdf_path = self._generate_pdf_safe(report_data, {
            "session": session,
            "questions": questions,
            "evaluations": evaluations,
        })
        report_data["pdf_path"] = pdf_path

        # --- Persist report ------------------------------------------------
        self.db.save_report(report_data)
        logger.info("Report '%s' saved.", report_id)

        # --- Update session status -----------------------------------------
        self.db.update_session(session_id, {
            "status": "completed",
            "end_time": now,
            "overall_score": overall_score,
        })
        logger.info("Session '%s' marked as completed with overall_score=%.2f.", session_id, overall_score)

        return {
            "report_id": report_id,
            "session_id": session_id,
            "overall_score": overall_score,
            "dimension_scores": dimension_scores,
            "strengths": all_strengths,
            "weaknesses": all_weaknesses,
            "learning_roadmap": recommendations_data.get("learning_roadmap", []),
            "recommended_topics": recommendations_data.get("recommended_topics", []),
            "summary": summary_data.get("summary", ""),
            "pdf_path": pdf_path,
            "status": "completed",
        }

    # ------------------------------------------------------------------
    # 5. Session Progress
    # ------------------------------------------------------------------

    def get_session_progress(self, session_id: str) -> dict[str, Any]:
        """Return current progress snapshot for a session."""
        session = self._get_session_or_raise(session_id)
        evaluations = self.db.get_session_evaluations(session_id)

        current = session.get("current_question", 0)
        total = session.get("total_questions", settings.NUM_QUESTIONS)
        scores_so_far = [ev.get("overall_score", 0) for ev in evaluations if ev.get("overall_score") is not None]
        avg_score = round(sum(scores_so_far) / len(scores_so_far), 2) if scores_so_far else 0.0

        return {
            "session_id": session_id,
            "status": session.get("status", "unknown"),
            "current_question": current,
            "total_questions": total,
            "questions_answered": len(evaluations),
            "completion_pct": round((current / total) * 100, 1) if total else 0,
            "average_score": avg_score,
            "scores": scores_so_far,
        }

    # ==================================================================
    # Internal helpers
    # ==================================================================

    def _get_session_or_raise(self, session_id: str) -> dict[str, Any]:
        """Fetch session from DB or raise ValueError."""
        session = self.db.get_session(session_id)
        if not session:
            logger.error("Session '%s' not found.", session_id)
            raise ValueError(f"Session '{session_id}' not found.")
        return session

    def _generate_and_save_question(
        self,
        session_id: str,
        resume: dict[str, Any],
        job_role: str,
        difficulty: str,
        interview_type: str,
        question_number: int,
        previous_questions: list[str],
    ) -> dict[str, Any]:
        """Generate a question, persist it, update session, and return it."""
        # Retrieve RAG context from resume embeddings
        context = self._retrieve_context(resume, job_role)

        # Generate question via question_generator
        try:
            generated = self.question_generator.generate_question(
                job_role=job_role,
                difficulty=difficulty,
                interview_type=interview_type,
                context=context,
                previous_questions=previous_questions,
                resume_data=resume,
            )
        except Exception:
            logger.exception("Question generation failed – using fallback.")
            generated = {
                "question_text": f"Tell me about your experience relevant to the {job_role} role.",
                "question_type": interview_type,
                "difficulty": difficulty,
            }

        question_id = generate_uuid()
        question_text = generated.get("question_text", generated.get("question", ""))
        question_type = generated.get("question_type", interview_type)
        q_difficulty = generated.get("difficulty", difficulty)

        question_data: dict[str, Any] = {
            "id": question_id,
            "session_id": session_id,
            "question_number": question_number,
            "question_text": question_text,
            "question_type": question_type,
            "difficulty": q_difficulty,
            "context_used": context,
            "created_at": datetime.now(timezone.utc),
        }
        self.db.save_question(question_data)

        # Update session progress
        self.db.update_session(session_id, {"current_question": question_number})

        total = self.db.get_session(session_id).get("total_questions", settings.NUM_QUESTIONS) if self.db.get_session(session_id) else settings.NUM_QUESTIONS

        result: dict[str, Any] = {
            "question_id": question_id,
            "question_number": question_number,
            "question_text": question_text,
            "question_type": question_type,
            "difficulty": q_difficulty,
            "is_last": question_number >= total,
        }
        logger.info("Question %d served for session '%s'.", question_number, session_id)
        return result

    def _retrieve_context(self, resume: dict[str, Any], job_role: str) -> str:
        """Retrieve RAG context from the resume's embedded documents."""
        try:
            resume_id = resume.get("id", "")
            if not resume_id:
                return ""
            query = f"{job_role} interview skills experience"
            results = self.rag_service.query(query=query, resume_id=resume_id, top_k=3)
            if isinstance(results, list):
                return "\n\n".join(str(r) for r in results)
            if isinstance(results, str):
                return results
            return str(results) if results else ""
        except Exception:
            logger.warning("RAG context retrieval failed – proceeding without context.")
            return ""

    def _aggregate_dimension_scores(self, evaluations: list[dict[str, Any]]) -> dict[str, float]:
        """Average each scoring dimension across all evaluations."""
        from backend.services.evaluation_engine import SCORE_DIMENSIONS

        if not evaluations:
            return {dim: 0.0 for dim in SCORE_DIMENSIONS}

        aggregated: dict[str, float] = {}
        for dim in SCORE_DIMENSIONS:
            values = []
            for ev in evaluations:
                val = ev.get(dim)
                if val is not None:
                    try:
                        values.append(float(val))
                    except (ValueError, TypeError):
                        pass
            aggregated[dim] = round(sum(values) / len(values), 2) if values else 5.0
        return aggregated

    def _weighted_overall(self, dimension_scores: dict[str, float]) -> float:
        """Calculate the weighted overall score from dimension averages."""
        from backend.services.evaluation_engine import SCORE_WEIGHTS

        total = sum(
            dimension_scores.get(dim, 5.0) * weight
            for dim, weight in SCORE_WEIGHTS.items()
        )
        return round(total, 2)

    def _generate_summary_safe(self, session_data: dict[str, Any]) -> dict[str, Any]:
        """Call Granite summary generation with error handling."""
        try:
            result = self.granite.generate_summary(session_data)
            if isinstance(result, dict):
                return result
            if isinstance(result, str):
                return {"summary": result}
            return {"summary": ""}
        except Exception:
            logger.exception("Summary generation failed.")
            return {"summary": "Interview session completed. Please review individual question evaluations for details."}

    def _generate_recommendations_safe(self, session_data: dict[str, Any]) -> dict[str, Any]:
        """Call Granite recommendations generation with error handling."""
        try:
            result = self.granite.generate_recommendations(session_data)
            if isinstance(result, dict):
                return result
            return {"learning_roadmap": [], "recommended_topics": []}
        except Exception:
            logger.exception("Recommendations generation failed.")
            return {
                "learning_roadmap": ["Review core concepts for your target role"],
                "recommended_topics": ["Data structures", "System design", "Behavioural interview techniques"],
            }

    def _generate_pdf_safe(
        self,
        report_data: dict[str, Any],
        session_data: dict[str, Any],
    ) -> str:
        """Generate PDF report with error handling; returns path or empty string."""
        try:
            from backend.services.pdf_generator import PDFReportGenerator

            generator = PDFReportGenerator()
            path = generator.generate_report(report_data=report_data, session_data=session_data)
            logger.info("PDF report generated at '%s'.", path)
            return path
        except Exception:
            logger.exception("PDF generation failed – skipping.")
            return ""
