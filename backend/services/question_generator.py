"""
Question Generator Service

Orchestrates interview-question generation by combining RAG-based context
retrieval with IBM Granite model inference.  Each generated question is
tailored to the candidate's resume, the target job role, and the desired
difficulty and interview type.
"""

from typing import Optional

from backend.config import get_settings
from backend.services.granite_service import GraniteService
from backend.services.logger import get_logger
from backend.services.rag_service import RAGService

logger = get_logger(__name__)


class QuestionGenerator:
    """Generates interview questions using RAG context + Granite inference."""

    def __init__(
        self,
        granite_service: GraniteService,
        rag_service: RAGService,
    ) -> None:
        """Construct the generator.

        Parameters
        ----------
        granite_service:
            Pre-initialised :class:`GraniteService` used for text generation.
        rag_service:
            Pre-initialised :class:`RAGService` used for context retrieval.
        """
        self._granite = granite_service
        self._rag = rag_service
        self.settings = get_settings()
        logger.info("QuestionGenerator initialised")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_question(
        self,
        job_role: str,
        difficulty: str,
        interview_type: str,
        session_id: str = "",
        resume_id: str = "",
        question_number: int = 1,
        previous_questions: Optional[list[str]] = None,
        context: Optional[str] = None,
        resume_data: Optional[dict] = None,
    ) -> dict:
        """Generate a single interview question.

        The method:
        1. Retrieves relevant resume context via RAG.
        2. Determines the question type (HR / Technical) based on the
           interview type and the current question number.
        3. Delegates to :pymeth:`GraniteService.generate_questions` for
           actual generation.
        4. Returns a structured dict.

        Parameters
        ----------
        session_id:
            Current interview-session identifier (for logging).
        resume_id:
            Resume to ground the question in.
        job_role:
            Target job role (e.g. ``"Data Scientist"``).
        difficulty:
            One of ``"easy"``, ``"medium"``, ``"hard"``.
        interview_type:
            One of ``"hr"``, ``"technical"``, ``"mixed"``.
        question_number:
            1-based index of this question within the session.
        previous_questions:
            List of previously asked question texts so the model can avoid
            repetition.  Defaults to ``None`` (no history).

        Returns
        -------
        dict
            ``{ question, type, difficulty, hints, question_number }``
        """
        logger.info(
            "Generating question %d for session '%s' (role=%s, diff=%s, "
            "type=%s)",
            question_number,
            session_id,
            job_role,
            difficulty,
            interview_type,
        )

        # 1. Build context from RAG unless the interview engine already did it.
        if context is None:
            resume_id = resume_id or (resume_data or {}).get("id", "")
            context = self._build_context(resume_id, job_role)

        # 2. Determine question type for this question
        question_type = self._determine_question_type(
            interview_type, question_number
        )

        # 3. Serialise previous questions
        prev_str = "None"
        if previous_questions:
            prev_str = "\n".join(
                f"{i+1}. {q}" for i, q in enumerate(previous_questions)
            )

        # 4. Call Granite
        try:
            result = self._granite.generate_questions(
                context=context,
                job_role=job_role,
                difficulty=difficulty,
                interview_type=interview_type,
                question_number=question_number,
                total_questions=self.settings.NUM_QUESTIONS,
                previous_questions=prev_str,
            )

            # Normalise and enrich the result
            result["question_number"] = question_number
            result.setdefault("type", question_type)
            result.setdefault("question_type", result.get("type", question_type))
            result.setdefault("difficulty", difficulty)
            result.setdefault("hints", [])
            result.setdefault("question_text", result.get("question", ""))

            # Ensure the question text is a non-empty string
            if not result.get("question") and not result.get("question_text"):
                raise ValueError("Granite returned an empty question")

            logger.info(
                "Generated question %d (type=%s): %s",
                question_number,
                result["type"],
                result["question"][:80],
            )
            return result

        except Exception as exc:
            logger.error(
                "Question generation failed for session '%s', q#%d: %s",
                session_id,
                question_number,
                exc,
            )
            # Return a sensible fallback so the session can continue
            fallback = self._fallback_question(
                job_role, question_type, difficulty, question_number
            )
            return fallback

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_context(self, resume_id: str, job_role: str) -> str:
        """Retrieve relevant resume context from the RAG index.

        Parameters
        ----------
        resume_id:
            The resume whose collection to search.
        job_role:
            Used as the semantic query so the most role-relevant chunks are
            returned.

        Returns
        -------
        str
            Concatenated context text, or a placeholder if nothing is found.
        """
        if not resume_id:
            logger.debug("No resume_id provided; skipping RAG retrieval")
            return f"Job role: {job_role}. No resume context available."

        context = self._rag.retrieve_context(
            resume_id=resume_id,
            query=f"{job_role} skills experience projects qualifications",
            n_results=5,
        )

        if context:
            return context

        logger.debug(
            "RAG returned empty context for resume '%s'; using fallback",
            resume_id,
        )
        return f"Job role: {job_role}. No specific resume context retrieved."

    @staticmethod
    def _determine_question_type(
        interview_type: str, question_number: int
    ) -> str:
        """Decide whether this question should be HR or Technical.

        Parameters
        ----------
        interview_type:
            ``"hr"``, ``"technical"``, or ``"mixed"``.
        question_number:
            1-based question index.

        Returns
        -------
        str
            ``"HR/Behavioral"`` or ``"Technical"``.
        """
        interview_type_lower = interview_type.lower().strip()

        if interview_type_lower == "hr":
            return "HR/Behavioral"
        if interview_type_lower == "technical":
            return "Technical"

        # Mixed: alternate, starting with Technical on odd numbers
        return "Technical" if question_number % 2 == 1 else "HR/Behavioral"

    @staticmethod
    def _fallback_question(
        job_role: str,
        question_type: str,
        difficulty: str,
        question_number: int,
    ) -> dict:
        """Return a generic fallback question when generation fails.

        This ensures the interview session can always proceed even if the
        model is temporarily unreachable.
        """
        if question_type == "HR/Behavioral":
            fallback_questions = [
                f"Tell me about a challenging situation you faced in a "
                f"previous role and how you handled it.",
                f"Describe a time when you had to work with a difficult team "
                f"member. How did you manage the relationship?",
                f"What motivates you to apply for a {job_role} position?",
                f"Can you describe a project you are most proud of and why?",
                f"How do you prioritise tasks when you have multiple "
                f"deadlines approaching?",
            ]
        else:
            fallback_questions = [
                f"Explain a core concept related to the {job_role} role that "
                f"you consider essential.",
                f"Walk me through how you would design a system relevant to "
                f"a {job_role} position.",
                f"What tools and technologies do you prefer for your work as "
                f"a {job_role}, and why?",
                f"Describe a technical problem you solved recently and the "
                f"approach you took.",
                f"How do you ensure the quality and maintainability of your "
                f"work?",
            ]

        idx = (question_number - 1) % len(fallback_questions)
        return {
            "question": fallback_questions[idx],
            "question_text": fallback_questions[idx],
            "type": question_type,
            "question_type": question_type,
            "difficulty": difficulty,
            "hints": ["Take your time to structure your answer clearly."],
            "question_number": question_number,
            "is_fallback": True,
        }
