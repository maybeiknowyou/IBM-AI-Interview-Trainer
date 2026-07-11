"""
Evaluation Engine - Multi-dimensional Answer Evaluation

Evaluates interview answers across 8 dimensions using IBM Granite.
Each answer is scored on: technical_accuracy, communication, grammar,
confidence, problem_solving, completeness, professionalism, star_method.

All scores are normalized to 0-10 range and a weighted overall score is computed.
"""

import json
from typing import Any

from backend.services.granite_service import GraniteService
from backend.services.logger import get_logger
from backend.services.utils import parse_json_safely

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Score dimension weights – MUST sum to 1.0
# ---------------------------------------------------------------------------
SCORE_WEIGHTS: dict[str, float] = {
    "technical_accuracy": 0.20,
    "communication": 0.15,
    "grammar": 0.10,
    "confidence": 0.10,
    "problem_solving": 0.15,
    "completeness": 0.10,
    "professionalism": 0.10,
    "star_method": 0.10,
}

SCORE_DIMENSIONS: list[str] = list(SCORE_WEIGHTS.keys())

# Default score used when a dimension is missing or unparseable
_DEFAULT_SCORE: float = 5.0


class EvaluationEngine:
    """Evaluates candidate answers across 8 scoring dimensions via IBM Granite."""

    def __init__(self, granite_service: GraniteService) -> None:
        """
        Args:
            granite_service: Pre-configured GraniteService instance for AI calls.
        """
        self.granite = granite_service
        logger.info("EvaluationEngine initialised.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(
        self,
        question: str,
        answer: str,
        job_role: str,
        context: str = "",
    ) -> dict[str, Any]:
        """Perform a full 8-dimension evaluation of a candidate answer.

        Args:
            question: The interview question that was asked.
            answer: The candidate's response text.
            job_role: Target job role (e.g. "Senior Backend Engineer").
            context: Optional resume / RAG context for richer evaluation.

        Returns:
            dict with keys for each scoring dimension (float 0-10),
            ``overall_score`` (weighted float 0-10), ``feedback`` (str),
            ``strengths`` (list[str]), and ``weaknesses`` (list[str]).
        """
        logger.info(
            "Starting evaluation for job_role='%s', question length=%d, answer length=%d",
            job_role,
            len(question),
            len(answer),
        )

        # Guard: empty answer
        if not answer or not answer.strip():
            logger.warning("Empty answer received – returning minimum scores.")
            return self._empty_answer_result()

        # --- Step 1: Call Granite for raw evaluation -----------------------
        raw_eval: dict[str, Any] = self._call_granite(question, answer, job_role, context)

        # --- Step 2: Validate & normalise every score ---------------------
        validated: dict[str, Any] = self._validate_scores(raw_eval)

        # --- Step 3: Calculate overall weighted score ---------------------
        validated["overall_score"] = self._calculate_overall_score(validated)

        logger.info(
            "Evaluation complete – overall_score=%.2f",
            validated["overall_score"],
        )
        return validated

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _call_granite(
        self,
        question: str,
        answer: str,
        job_role: str,
        context: str,
    ) -> dict[str, Any]:
        """Invoke GraniteService.evaluate_answer with full error handling.

        Returns a dict (possibly with missing keys) – never raises.
        """
        try:
            result = self.granite.evaluate_answer(
                question=question,
                answer=answer,
                job_role=job_role,
                context=context,
            )
            if isinstance(result, dict):
                logger.debug("Granite returned valid dict with keys: %s", list(result.keys()))
                return result
            # Granite returned a string – try to parse as JSON
            if isinstance(result, str):
                logger.debug("Granite returned string response – attempting JSON parse.")
                parsed = self._parse_evaluation(result)
                return parsed
            logger.warning("Granite returned unexpected type %s – using defaults.", type(result).__name__)
            return {}
        except Exception:
            logger.exception("Granite evaluate_answer call failed – using default scores.")
            return {}

    def _parse_evaluation(self, raw_response: str) -> dict[str, Any]:
        """Parse a raw Granite text response into a structured dict.

        Tries ``parse_json_safely`` first; on failure, attempts to extract
        a JSON object substring from the text.
        """
        if not raw_response or not raw_response.strip():
            logger.warning("Empty raw response received for parsing.")
            return {}

        # Primary parse
        parsed = parse_json_safely(raw_response)
        if parsed:
            logger.debug("Successfully parsed evaluation JSON on first attempt.")
            return parsed

        # Fallback: try to locate a JSON block inside markdown fences
        try:
            text = raw_response
            # Strip markdown code fences if present
            if "```json" in text:
                text = text.split("```json", 1)[1]
                text = text.split("```", 1)[0]
            elif "```" in text:
                text = text.split("```", 1)[1]
                text = text.split("```", 1)[0]

            # Find first '{' and last '}'
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                candidate = text[start : end + 1]
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    logger.debug("Extracted JSON from raw response via substring search.")
                    return parsed
        except (json.JSONDecodeError, ValueError, IndexError):
            logger.warning("Could not extract JSON from raw Granite response.")

        logger.warning("All JSON parse attempts failed – returning empty dict.")
        return {}

    def _validate_scores(self, scores: dict[str, Any]) -> dict[str, Any]:
        """Ensure every scoring dimension is a float clamped to [0, 10].

        Also preserves supplementary text fields (feedback, strengths,
        weaknesses) with safe defaults.
        """
        validated: dict[str, Any] = {}

        for dimension in SCORE_DIMENSIONS:
            raw_value = scores.get(dimension)
            validated[dimension] = self._to_clamped_float(raw_value, dimension)

        # Preserve non-score metadata fields
        validated["feedback"] = self._safe_string(scores.get("feedback", ""))
        validated["strengths"] = self._safe_string_list(scores.get("strengths", []))
        validated["weaknesses"] = self._safe_string_list(scores.get("weaknesses", []))
        validated["improved_answer"] = self._safe_string(scores.get("improved_answer", ""))

        return validated

    def _calculate_overall_score(self, scores: dict[str, Any]) -> float:
        """Compute the weighted average across all scoring dimensions."""
        total: float = 0.0
        for dimension, weight in SCORE_WEIGHTS.items():
            dim_score = scores.get(dimension, _DEFAULT_SCORE)
            if not isinstance(dim_score, (int, float)):
                dim_score = _DEFAULT_SCORE
            total += float(dim_score) * weight
        return round(total, 2)

    # ------------------------------------------------------------------
    # Utility / coercion helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_clamped_float(value: Any, dimension: str) -> float:
        """Convert *value* to a float in [0, 10], logging on coercion."""
        if value is None:
            logger.debug("Dimension '%s' missing – defaulting to %.1f", dimension, _DEFAULT_SCORE)
            return _DEFAULT_SCORE
        try:
            numeric = float(value)
            clamped = max(0.0, min(10.0, numeric))
            if clamped != numeric:
                logger.debug(
                    "Dimension '%s' clamped from %.2f to %.2f",
                    dimension,
                    numeric,
                    clamped,
                )
            return round(clamped, 2)
        except (ValueError, TypeError):
            logger.warning(
                "Cannot convert dimension '%s' value %r to float – defaulting to %.1f",
                dimension,
                value,
                _DEFAULT_SCORE,
            )
            return _DEFAULT_SCORE

    @staticmethod
    def _safe_string(value: Any) -> str:
        """Return *value* as a string or empty string."""
        if isinstance(value, str):
            return value
        if value is None:
            return ""
        return str(value)

    @staticmethod
    def _safe_string_list(value: Any) -> list[str]:
        """Return *value* as a list[str] with best-effort coercion."""
        if isinstance(value, list):
            return [str(item) for item in value if item]
        if isinstance(value, str):
            # Try JSON-encoded list
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [str(i) for i in parsed if i]
            except (json.JSONDecodeError, ValueError):
                pass
            # Comma-separated fallback
            if "," in value:
                return [s.strip() for s in value.split(",") if s.strip()]
            return [value] if value.strip() else []
        return []

    def _empty_answer_result(self) -> dict[str, Any]:
        """Return a result dict for an empty / blank answer."""
        result: dict[str, Any] = {dim: 0.0 for dim in SCORE_DIMENSIONS}
        result["overall_score"] = 0.0
        result["feedback"] = "No answer was provided. Please attempt to answer the question."
        result["strengths"] = []
        result["weaknesses"] = ["No answer provided"]
        result["improved_answer"] = ""
        return result
