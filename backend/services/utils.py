"""
Utility functions for the Interview Trainer Agent.

A collection of pure, reusable helpers used across multiple services.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


def generate_uuid() -> str:
    """
    Generate a new random UUID4 string.

    Returns
    -------
    str
        A 36-character UUID string (e.g. ``'550e8400-e29b-41d4-a716-446655440000'``).
    """
    return str(uuid4())


def clean_text(text: str) -> str:
    """
    Normalise and clean raw text extracted from documents.

    * Strips leading/trailing whitespace
    * Collapses multiple spaces and newlines into single spaces
    * Removes non-printable / control characters (preserving common
      punctuation and Unicode letters)
    * Normalises Unicode to NFC form

    Parameters
    ----------
    text : str
        Raw input text.

    Returns
    -------
    str
        Cleaned text.
    """
    if not text:
        return ""

    # Normalise Unicode
    text = unicodedata.normalize("NFC", text)

    # Remove control characters except newline and tab
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)

    # Replace tabs with spaces
    text = text.replace("\t", " ")

    # Collapse multiple newlines into a single newline
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Collapse multiple spaces into one
    text = re.sub(r" {2,}", " ", text)

    # Strip each line individually, then rejoin
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(lines)

    return text.strip()


def parse_json_safely(text: str) -> dict[str, Any]:
    """
    Extract and parse JSON from a block of text that may contain surrounding
    prose, markdown fences, or other non-JSON content.

    The function tries, in order:

    1. Direct ``json.loads`` on the full text.
    2. Extraction of the first ``{…}`` block via brace-matching.
    3. Extraction from markdown code fences (````json … ` `` `` ``).

    Parameters
    ----------
    text : str
        Text potentially containing a JSON object.

    Returns
    -------
    dict[str, Any]
        Parsed dictionary.  Returns ``{}`` if parsing fails entirely.
    """
    if not text or not text.strip():
        return {}

    cleaned = text.strip()

    # Attempt 1 – direct parse
    try:
        result = json.loads(cleaned)
        if isinstance(result, dict):
            return result
    except (json.JSONDecodeError, TypeError):
        pass

    # Attempt 2 – extract from markdown code fence
    fence_pattern = re.compile(r"```(?:json)?\s*\n?(.*?)\n?\s*```", re.DOTALL)
    fence_match = fence_pattern.search(cleaned)
    if fence_match:
        try:
            result = json.loads(fence_match.group(1).strip())
            if isinstance(result, dict):
                return result
        except (json.JSONDecodeError, TypeError):
            pass

    # Attempt 3 – find first balanced { … } block via brace counting
    start_idx = cleaned.find("{")
    if start_idx != -1:
        depth = 0
        end_idx = start_idx
        in_string = False
        escape_next = False

        for i in range(start_idx, len(cleaned)):
            char = cleaned[i]

            if escape_next:
                escape_next = False
                continue

            if char == "\\":
                escape_next = True
                continue

            if char == '"' and not escape_next:
                in_string = not in_string
                continue

            if in_string:
                continue

            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break

        if depth == 0:
            candidate = cleaned[start_idx : end_idx + 1]
            try:
                result = json.loads(candidate)
                if isinstance(result, dict):
                    return result
            except (json.JSONDecodeError, TypeError):
                pass

    return {}


def format_timestamp(dt: datetime | None = None) -> str:
    """
    Format a datetime object as an ISO-8601 string.

    Parameters
    ----------
    dt : datetime, optional
        The datetime to format.  Defaults to the current UTC time.

    Returns
    -------
    str
        ISO-formatted timestamp string.
    """
    if dt is None:
        dt = datetime.now(timezone.utc)
    return dt.isoformat()


def truncate_text(text: str, max_length: int = 500) -> str:
    """
    Truncate *text* to at most *max_length* characters, appending ``"…"``
    if truncation occurs.

    Parameters
    ----------
    text : str
        Text to truncate.
    max_length : int
        Maximum number of characters (default 500).

    Returns
    -------
    str
        The (possibly truncated) text.
    """
    if not text:
        return ""
    if len(text) <= max_length:
        return text
    return text[: max_length - 1] + "…"


def calculate_percentage(value: float, total: float) -> float:
    """
    Calculate *value* as a percentage of *total*, rounded to two decimals.

    Returns ``0.0`` when *total* is zero to avoid ``ZeroDivisionError``.

    Parameters
    ----------
    value : float
        Numerator.
    total : float
        Denominator.

    Returns
    -------
    float
        Percentage value (0–100).
    """
    if total == 0:
        return 0.0
    return round((value / total) * 100, 2)


def sanitize_filename(filename: str) -> str:
    """
    Produce a filesystem-safe version of *filename*.

    * Strips directory components
    * Replaces disallowed characters with underscores
    * Collapses runs of underscores
    * Truncates the base name to 200 characters (preserving extension)

    Parameters
    ----------
    filename : str
        Original filename.

    Returns
    -------
    str
        Sanitised filename.
    """
    if not filename:
        return "unnamed_file"

    # Keep only the basename (no directory traversal)
    filename = filename.replace("\\", "/").split("/")[-1]

    # Replace disallowed chars
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename)

    # Collapse consecutive underscores
    filename = re.sub(r"_{2,}", "_", filename)

    # Strip leading/trailing underscores and dots
    filename = filename.strip("_.")

    if not filename:
        return "unnamed_file"

    # Truncate base name while preserving extension
    name, _, ext = filename.rpartition(".")
    if not name:
        # No extension present; the whole string is the name
        return filename[:200]

    return f"{name[:200]}.{ext}"
