"""
IBM Granite Service - watsonx.ai Integration

Handles all AI interactions through IBM watsonx.ai using Granite models.
Every AI call goes through this service - never use OpenAI, Gemini, or Claude.
"""

import json
import time
from typing import Optional

from ibm_watsonx_ai import Credentials
from ibm_watsonx_ai.foundation_models import ModelInference

from backend.config import get_settings
from backend.services.logger import get_logger
from backend.services.utils import parse_json_safely

logger = get_logger(__name__)

_MAX_RETRIES = 3
_BASE_BACKOFF_SECONDS = 1.0


class GraniteService:
    """Service for IBM Granite model interactions via watsonx.ai.

    All generative-AI functionality in the Interview Trainer Agent is routed
    through this single service.  It wraps the ``ibm_watsonx_ai`` SDK so that
    callers never need to think about credentials, model parameters, or prompt
    template loading.
    """

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def __init__(self) -> None:
        """Construct the service and eagerly initialize the model client."""
        self.settings = get_settings()
        self._model: Optional[ModelInference] = None
        self._initialize_model()

    def _initialize_model(self) -> None:
        """Initialize IBM watsonx.ai ``ModelInference`` client.

        Raises
        ------
        RuntimeError
            If the model cannot be initialized (invalid credentials, network
            issues, etc.).
        """
        if not self.settings.IBM_API_KEY or not self.settings.IBM_PROJECT_ID:
            logger.warning(
                "IBM watsonx credentials are not configured. Granite calls will "
                "use service-level fallbacks until IBM_API_KEY and IBM_PROJECT_ID "
                "are provided."
            )
            return

        try:
            credentials = Credentials(
                url=self.settings.WATSONX_URL,
                api_key=self.settings.IBM_API_KEY,
            )
            self._model = ModelInference(
                model_id=self.settings.GRANITE_MODEL_ID,
                credentials=credentials,
                project_id=self.settings.IBM_PROJECT_ID,
                params={
                    "max_new_tokens": self.settings.MAX_NEW_TOKENS,
                    "temperature": self.settings.TEMPERATURE,
                    "top_p": self.settings.TOP_P,
                    "top_k": self.settings.TOP_K,
                    "repetition_penalty": self.settings.REPETITION_PENALTY,
                },
            )
            logger.info(
                "IBM Granite model initialized successfully "
                "(model_id=%s, project_id=%s)",
                self.settings.GRANITE_MODEL_ID,
                self.settings.IBM_PROJECT_ID,
            )
        except Exception as exc:
            logger.error("Failed to initialize Granite model: %s", exc)
            self._model = None

    # ------------------------------------------------------------------
    # Core chat method (with retry / exponential back-off)
    # ------------------------------------------------------------------

    def chat(
        self,
        messages: list[dict],
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Send a chat request to IBM Granite and return the response text.

        The call is retried up to ``_MAX_RETRIES`` times with exponential
        back-off on transient failures.

        Parameters
        ----------
        messages:
            A list of message dicts, each with ``role`` and ``content`` keys.
        max_tokens:
            Override for ``max_new_tokens``.  ``None`` keeps the default.
        temperature:
            Override for ``temperature``.  ``None`` keeps the default.

        Returns
        -------
        str
            The assistant's response content.

        Raises
        ------
        RuntimeError
            If all retry attempts are exhausted.
        """
        if self._model is None:
            raise RuntimeError(
                "Granite model is unavailable. Configure IBM_API_KEY and "
                "IBM_PROJECT_ID to enable watsonx.ai generation."
            )

        params: dict = {}
        if max_tokens is not None:
            params["max_new_tokens"] = max_tokens
        if temperature is not None:
            params["temperature"] = temperature

        last_exception: Optional[Exception] = None

        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                response = self._model.chat(
                    messages=messages,
                    params=params if params else None,
                )

                # The SDK returns a dict mirroring the OpenAI chat-completion
                # schema.  Extract the assistant content from it.
                if isinstance(response, dict):
                    choices = response.get("choices", [])
                    if choices:
                        content = (
                            choices[0]
                            .get("message", {})
                            .get("content", "")
                        )
                        if content:
                            return content.strip()
                    # Fallback: some SDK versions put text at top level
                    if "generated_text" in response:
                        return str(response["generated_text"]).strip()

                # Last resort – stringify whatever we got back.
                return str(response).strip()

            except Exception as exc:
                last_exception = exc
                if attempt < _MAX_RETRIES:
                    wait = _BASE_BACKOFF_SECONDS * (2 ** (attempt - 1))
                    logger.warning(
                        "Granite chat attempt %d/%d failed (%s). "
                        "Retrying in %.1fs …",
                        attempt,
                        _MAX_RETRIES,
                        exc,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    logger.error(
                        "Granite chat failed after %d attempts: %s",
                        _MAX_RETRIES,
                        exc,
                    )

        raise RuntimeError(
            f"Granite chat failed after {_MAX_RETRIES} attempts: "
            f"{last_exception}"
        )

    # ------------------------------------------------------------------
    # Prompt helpers
    # ------------------------------------------------------------------

    def _load_prompt(self, prompt_name: str) -> str:
        """Load a prompt template from the prompts directory.

        Parameters
        ----------
        prompt_name:
            Filename (e.g. ``"system_prompt.txt"``).

        Returns
        -------
        str
            Raw template text.

        Raises
        ------
        FileNotFoundError
            If the file does not exist at the expected path.
        """
        prompt_path = f"{self.settings.PROMPTS_DIR}/{prompt_name}"
        try:
            with open(prompt_path, "r", encoding="utf-8") as fh:
                template = fh.read()
            logger.debug("Loaded prompt template: %s", prompt_name)
            return template
        except FileNotFoundError:
            logger.error("Prompt file not found: %s", prompt_path)
            raise

    def _format_prompt(self, template: str, **kwargs: object) -> str:
        """Safely format a prompt template with the supplied variables.

        Parameters
        ----------
        template:
            A Python format-string with ``{placeholder}`` markers.
        **kwargs:
            Replacement values.

        Returns
        -------
        str
            The fully-expanded prompt.

        Raises
        ------
        KeyError
            If a required placeholder is missing from *kwargs*.
        """
        try:
            return template.format(**kwargs)
        except KeyError as exc:
            logger.error("Missing prompt variable: %s", exc)
            raise

    # ------------------------------------------------------------------
    # High-level generation helpers
    # ------------------------------------------------------------------

    def generate_questions(
        self,
        context: str,
        job_role: str,
        difficulty: str,
        interview_type: str,
        question_number: int = 1,
        total_questions: int = 10,
        previous_questions: str = "None",
    ) -> dict:
        """Generate an interview question using Granite.

        Parameters
        ----------
        context:
            Relevant resume / role context retrieved from RAG.
        job_role:
            Target job role (e.g. ``"Backend Engineer"``).
        difficulty:
            One of ``"easy"``, ``"medium"``, ``"hard"``.
        interview_type:
            One of ``"hr"``, ``"technical"``, ``"mixed"``.
        question_number:
            Current question index (1-based).
        total_questions:
            Total number of questions in the session.
        previous_questions:
            Stringified list of previously-asked questions to avoid repeats.

        Returns
        -------
        dict
            Parsed JSON with at least ``question``, ``type``, and ``hints``
            keys.
        """
        system_prompt = self._load_prompt("system_prompt.txt")
        question_template = self._load_prompt("question_prompt.txt")

        # Decide category for this particular question
        interview_type_lower = interview_type.lower()
        if interview_type_lower == "hr":
            question_type = "HR/Behavioral"
        elif interview_type_lower == "technical":
            question_type = "Technical"
        else:  # mixed – alternate between types
            question_type = (
                "Technical" if question_number % 2 == 1 else "HR/Behavioral"
            )

        formatted_prompt = self._format_prompt(
            question_template,
            question_type=question_type,
            job_role=job_role,
            difficulty=difficulty,
            question_number=question_number,
            total_questions=total_questions,
            context=context,
            previous_questions=previous_questions,
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": formatted_prompt},
        ]

        response = self.chat(messages, temperature=0.8)
        parsed = parse_json_safely(response)

        # Guarantee essential keys exist
        parsed.setdefault("question", response)
        parsed.setdefault("type", question_type)
        parsed.setdefault("hints", [])
        parsed.setdefault("difficulty", difficulty)
        return parsed

    def evaluate_answer(
        self,
        question: str,
        answer: str,
        job_role: str,
        context: str = "",
    ) -> dict:
        """Evaluate an answer across 8 scoring dimensions.

        Dimensions: technical_accuracy, communication, grammar, confidence,
        problem_solving, completeness, professionalism, star_method.

        Each dimension is scored 1-10.

        Parameters
        ----------
        question:
            The interview question that was asked.
        answer:
            The candidate's answer.
        job_role:
            Target job role.
        context:
            Optional resume context.

        Returns
        -------
        dict
            Parsed evaluation object with scores and optional comments.
        """
        system_prompt = self._load_prompt("system_prompt.txt")
        eval_template = self._load_prompt("evaluation_prompt.txt")

        formatted_prompt = self._format_prompt(
            eval_template,
            job_role=job_role,
            question=question,
            answer=answer,
            context=context if context else "No additional context available",
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": formatted_prompt},
        ]

        response = self.chat(messages, temperature=0.3)
        parsed = parse_json_safely(response)

        # Ensure all eight dimensions are present (default to 5 if missing)
        dimensions = [
            "technical_accuracy",
            "communication",
            "grammar",
            "confidence",
            "problem_solving",
            "completeness",
            "professionalism",
            "star_method",
        ]
        for dim in dimensions:
            if dim not in parsed:
                parsed[dim] = 5
            else:
                # Clamp to 1-10
                try:
                    parsed[dim] = max(1, min(10, int(parsed[dim])))
                except (ValueError, TypeError):
                    parsed[dim] = 5

        # Compute an overall score as the rounded mean
        total = sum(parsed[d] for d in dimensions)
        parsed.setdefault("overall_score", round(total / len(dimensions), 1))
        return parsed

    def generate_feedback(
        self,
        question: str,
        answer: str,
        evaluation: dict,
        job_role: str = "",
    ) -> dict:
        """Generate personalized feedback for a candidate's answer.

        Parameters
        ----------
        question:
            The interview question.
        answer:
            The candidate's answer.
        evaluation:
            The evaluation dict from :pymeth:`evaluate_answer`.
        job_role:
            Target job role.

        Returns
        -------
        dict
            Parsed feedback object with strengths, improvements, and model
            answer.
        """
        system_prompt = self._load_prompt("system_prompt.txt")
        feedback_template = self._load_prompt("feedback_prompt.txt")

        formatted_prompt = self._format_prompt(
            feedback_template,
            job_role=job_role,
            question=question,
            answer=answer,
            technical_accuracy=evaluation.get("technical_accuracy", 0),
            communication=evaluation.get("communication", 0),
            grammar=evaluation.get("grammar", 0),
            confidence=evaluation.get("confidence", 0),
            problem_solving=evaluation.get("problem_solving", 0),
            completeness=evaluation.get("completeness", 0),
            professionalism=evaluation.get("professionalism", 0),
            star_method=evaluation.get("star_method", 0),
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": formatted_prompt},
        ]

        response = self.chat(messages, temperature=0.5)
        parsed = parse_json_safely(response)

        # Guarantee expected keys
        parsed.setdefault("strengths", [])
        parsed.setdefault("improvements", [])
        parsed.setdefault("model_answer", "")
        parsed.setdefault("tips", [])
        return parsed

    def generate_summary(self, session_data: dict) -> dict:
        """Generate an overall interview-session summary report.

        Parameters
        ----------
        session_data:
            Aggregated session metrics.

        Returns
        -------
        dict
            Parsed summary with narrative text, key observations, and score
            breakdown.
        """
        system_prompt = self._load_prompt("system_prompt.txt")
        summary_template = self._load_prompt("summary_prompt.txt")

        formatted_prompt = self._format_prompt(
            summary_template,
            job_role=session_data.get("job_role", ""),
            difficulty=session_data.get("difficulty", ""),
            interview_type=session_data.get("interview_type", ""),
            total_questions=session_data.get("total_questions", 0),
            question_details=session_data.get("question_details", ""),
            avg_technical=session_data.get("avg_technical", 0),
            avg_communication=session_data.get("avg_communication", 0),
            avg_grammar=session_data.get("avg_grammar", 0),
            avg_confidence=session_data.get("avg_confidence", 0),
            avg_problem_solving=session_data.get("avg_problem_solving", 0),
            avg_completeness=session_data.get("avg_completeness", 0),
            avg_professionalism=session_data.get("avg_professionalism", 0),
            avg_star_method=session_data.get("avg_star_method", 0),
            overall_score=session_data.get("overall_score", 0),
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": formatted_prompt},
        ]

        response = self.chat(messages, temperature=0.4)
        parsed = parse_json_safely(response)

        parsed.setdefault("summary", response)
        parsed.setdefault("key_observations", [])
        parsed.setdefault("score_breakdown", {})
        return parsed

    def generate_recommendations(self, session_data: dict) -> dict:
        """Generate personalised learning recommendations.

        Parameters
        ----------
        session_data:
            Session metrics including weaknesses, strengths, and skills.

        Returns
        -------
        dict
            Parsed recommendations with resources, focus areas, and action
            items.
        """
        system_prompt = self._load_prompt("system_prompt.txt")
        rec_template = self._load_prompt("recommendation_prompt.txt")

        formatted_prompt = self._format_prompt(
            rec_template,
            job_role=session_data.get("job_role", ""),
            overall_score=session_data.get("overall_score", 0),
            weaknesses=json.dumps(session_data.get("weaknesses", [])),
            strengths=json.dumps(session_data.get("strengths", [])),
            skills=json.dumps(session_data.get("skills", [])),
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": formatted_prompt},
        ]

        response = self.chat(messages, temperature=0.6)
        parsed = parse_json_safely(response)

        parsed.setdefault("recommendations", [])
        parsed.setdefault("focus_areas", [])
        parsed.setdefault("resources", [])
        parsed.setdefault("action_items", [])
        return parsed
