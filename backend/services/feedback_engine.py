"""
Feedback Engine - Detailed Answer Feedback Generation

Generates actionable, structured feedback for interview answers using IBM Granite.
Produces strengths, improvement areas, suggestions, an improved sample answer,
and an encouraging closing note.
"""

import json
from typing import Any

from backend.services.granite_service import GraniteService
from backend.services.logger import get_logger
from backend.services.utils import parse_json_safely

logger = get_logger(__name__)


class FeedbackEngine:
    """Generates rich, structured feedback for candidate answers via IBM Granite."""

    def __init__(self, granite_service: GraniteService) -> None:
        """
        Args:
            granite_service: Pre-configured GraniteService instance.
        """
        self.granite = granite_service
        logger.info("FeedbackEngine initialised.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_feedback(
        self,
        question: str,
        answer: str,
        evaluation: dict[str, Any],
        job_role: str,
    ) -> dict[str, Any]:
        """Generate detailed feedback for a candidate answer.

        Args:
            question: The interview question that was asked.
            answer: The candidate's response text.
            evaluation: Evaluation scores dict (from EvaluationEngine).
            job_role: Target job role string.

        Returns:
            dict with keys: ``strengths`` (list[str]),
            ``improvements`` (list[str]), ``suggestions`` (list[str]),
            ``improved_answer`` (str), ``encouragement`` (str).
        """
        logger.info(
            "Generating feedback for job_role='%s', question length=%d",
            job_role,
            len(question),
        )

        # Guard: empty answer
        if not answer or not answer.strip():
            logger.warning("Empty answer – returning default feedback.")
            return self._empty_answer_feedback()

        # --- Call Granite -------------------------------------------------
        raw_feedback = self._call_granite(question, answer, evaluation)

        # --- Parse & structure --------------------------------------------
        structured = self._format_feedback_response(raw_feedback)

        logger.info(
            "Feedback generated – %d strengths, %d improvements, %d suggestions",
            len(structured.get("strengths", [])),
            len(structured.get("improvements", [])),
            len(structured.get("suggestions", [])),
        )
        return structured

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _call_granite(
        self,
        question: str,
        answer: str,
        evaluation: dict[str, Any],
    ) -> dict[str, Any]:
        """Invoke GraniteService.generate_feedback with error handling.

        Returns a dict (may have missing keys); never raises.
        """
        try:
            result = self.granite.generate_feedback(
                question=question,
                answer=answer,
                evaluation=evaluation,
            )
            if isinstance(result, dict):
                logger.debug("Granite returned dict for feedback.")
                return result
            if isinstance(result, str):
                logger.debug("Granite returned string – attempting JSON parse.")
                return self._parse_raw_text(result)
            logger.warning(
                "Granite returned unexpected type %s – using defaults.",
                type(result).__name__,
            )
            return {}
        except Exception:
            logger.exception("Granite generate_feedback call failed – using defaults.")
            return {}

    def _format_feedback_response(self, raw_response: dict[str, Any] | str) -> dict[str, Any]:
        """Parse raw Granite output into the canonical feedback structure.

        Handles both dict and string inputs, applies safe coercions, and
        fills in fallback defaults for any missing fields.
        """
        data: dict[str, Any]
        if isinstance(raw_response, str):
            data = self._parse_raw_text(raw_response)
        elif isinstance(raw_response, dict):
            data = raw_response
        else:
            data = {}

        return {
            "strengths": self._safe_string_list(
                data.get("strengths", []),
                fallback=["Attempted to answer the question"],
            ),
            "improvements": self._safe_string_list(
                data.get("improvements")
                or data.get("weaknesses")
                or data.get("areas_for_improvement")
                or data.get("areas_of_improvement")
                or [],
                fallback=["Consider providing more specific examples"],
            ),
            "suggestions": self._safe_string_list(
                data.get("suggestions")
                or data.get("recommendations")
                or data.get("tips")
                or [],
                fallback=["Practice structuring answers using the STAR method"],
            ),
            "improved_answer": self._safe_string(
                data.get("improved_answer")
                or data.get("sample_answer")
                or data.get("better_answer")
                or "",
                fallback="",
            ),
            "encouragement": self._safe_string(
                data.get("encouragement")
                or data.get("closing")
                or data.get("motivational_note")
                or "",
                fallback="Keep practising – every interview makes you stronger!",
            ),
        }

    def _parse_raw_text(self, text: str) -> dict[str, Any]:
        """Attempt to extract a JSON dict from raw text."""
        if not text or not text.strip():
            return {}

        # Primary parse via shared utility
        parsed = parse_json_safely(text)
        if parsed and isinstance(parsed, dict):
            return parsed

        # Fallback: extract JSON from markdown fences
        try:
            cleaned = text
            if "```json" in cleaned:
                cleaned = cleaned.split("```json", 1)[1]
                cleaned = cleaned.split("```", 1)[0]
            elif "```" in cleaned:
                cleaned = cleaned.split("```", 1)[1]
                cleaned = cleaned.split("```", 1)[0]

            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                candidate = cleaned[start : end + 1]
                result = json.loads(candidate)
                if isinstance(result, dict):
                    return result
        except (json.JSONDecodeError, ValueError, IndexError):
            logger.debug("JSON extraction from raw feedback text failed.")

        # Last-resort: try to interpret the whole string as plain feedback
        return {"strengths": [], "improvements": [], "suggestions": [], "improved_answer": text}

    # ------------------------------------------------------------------
    # Coercion utilities
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_string(value: Any, fallback: str = "") -> str:
        """Coerce *value* to str; use *fallback* if empty."""
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value is not None and not isinstance(value, str):
            converted = str(value).strip()
            if converted:
                return converted
        return fallback

    @staticmethod
    def _safe_string_list(value: Any, fallback: list[str] | None = None) -> list[str]:
        """Coerce *value* to list[str]; use *fallback* if result is empty."""
        result: list[str] = []
        if isinstance(value, list):
            result = [str(item).strip() for item in value if item and str(item).strip()]
        elif isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    result = [str(i).strip() for i in parsed if i and str(i).strip()]
            except (json.JSONDecodeError, ValueError):
                if "," in value:
                    result = [s.strip() for s in value.split(",") if s.strip()]
                elif value.strip():
                    result = [value.strip()]
        return result if result else (fallback or [])

    @staticmethod
    def _empty_answer_feedback() -> dict[str, Any]:
        """Feedback template when the candidate did not provide an answer."""
        return {
            "strengths": [],
            "improvements": [
                "You did not provide an answer. Always attempt to respond, even partially.",
                "If unsure, describe your thought process or related experience.",
            ],
            "suggestions": [
                "Break the question down into smaller parts and address each one.",
                "Use the STAR method (Situation, Task, Action, Result) to structure your response.",
                "It's okay to ask the interviewer for clarification before answering.",
            ],
            "improved_answer": "",
            "encouragement": (
                "Don't worry – not knowing an answer right away is perfectly normal. "
                "Preparation and practice will build your confidence over time!"
            ),
        }
