"""
Resume Parser Service

Extracts structured data from PDF resumes using PyMuPDF (primary) and
pdfplumber (fallback).  Sections, skills, education, experience, projects,
certifications, programming languages, frameworks, and tools are identified
via regex-based heuristics.
"""

import os
import re
from typing import Optional

from backend.services.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Known-entity lists (lowercase for case-insensitive matching)
# ---------------------------------------------------------------------------

PROGRAMMING_LANGUAGES: set[str] = {
    "python", "java", "javascript", "typescript", "c", "c++", "c#",
    "go", "golang", "rust", "ruby", "php", "swift", "kotlin", "scala",
    "r", "matlab", "sql", "bash", "powershell", "perl", "haskell",
    "lua", "dart", "objective-c", "groovy", "julia", "elixir", "clojure",
    "fortran", "cobol", "assembly", "vba", "vb.net", "f#", "erlang",
    "zig", "nim", "crystal", "solidity", "shell", "pl/sql", "t-sql",
    "apex", "abap",
}

FRAMEWORKS: set[str] = {
    "react", "angular", "vue", "vue.js", "svelte", "next.js", "nextjs",
    "nuxt.js", "nuxtjs", "gatsby", "django", "flask", "fastapi",
    "spring", "spring boot", "springboot", ".net", "asp.net", "express",
    "express.js", "node.js", "nodejs", "nest.js", "nestjs", "rails",
    "ruby on rails", "laravel", "symfony", "codeigniter",
    "tensorflow", "pytorch", "keras", "scikit-learn", "sklearn",
    "pandas", "numpy", "scipy", "matplotlib", "seaborn", "plotly",
    "opencv", "hugging face", "huggingface", "transformers", "langchain",
    "streamlit", "gradio", "pyspark", "spark", "hadoop",
    "flutter", "react native", "swiftui", "jetpack compose",
    "bootstrap", "tailwind", "tailwindcss", "material ui", "mui",
    "jquery", "redux", "mobx", "rxjs",
    "gin", "echo", "fiber", "actix", "rocket",
    "electron", "tauri",
}

TOOLS: set[str] = {
    "git", "github", "gitlab", "bitbucket", "docker", "kubernetes", "k8s",
    "aws", "amazon web services", "azure", "gcp", "google cloud",
    "jenkins", "travis ci", "circle ci", "github actions",
    "terraform", "ansible", "puppet", "chef", "vagrant",
    "jira", "confluence", "trello", "asana", "notion",
    "vs code", "vscode", "visual studio", "intellij", "pycharm", "eclipse",
    "postman", "swagger", "insomnia",
    "linux", "ubuntu", "centos", "debian", "windows server",
    "nginx", "apache", "caddy",
    "mysql", "postgresql", "postgres", "mongodb", "redis", "elasticsearch",
    "dynamodb", "cassandra", "sqlite", "mariadb", "oracle db",
    "firebase", "supabase", "heroku", "vercel", "netlify",
    "kafka", "rabbitmq", "celery", "airflow",
    "grafana", "prometheus", "datadog", "splunk", "new relic",
    "figma", "sketch", "adobe xd",
    "tableau", "power bi", "looker",
    "s3", "ec2", "lambda", "cloudformation", "ecs", "eks",
    "sagemaker", "watson", "watsonx",
    "chromadb", "pinecone", "weaviate", "milvus",
    "mlflow", "kubeflow", "dvc",
    "selenium", "cypress", "jest", "pytest", "junit", "mocha",
    "maven", "gradle", "npm", "yarn", "pip", "poetry", "conda",
}

# Headers used to locate resume sections (case-insensitive, order matters)
SECTION_HEADERS: dict[str, list[str]] = {
    "skills": [
        "skills", "technical skills", "core competencies", "competencies",
        "areas of expertise", "key skills", "technologies",
        "tools & technologies", "tools and technologies",
        "programming skills", "technology stack",
    ],
    "education": [
        "education", "academic background", "academic qualifications",
        "qualifications", "degrees",
    ],
    "experience": [
        "experience", "work experience", "professional experience",
        "employment history", "work history", "career history",
        "professional background",
    ],
    "projects": [
        "projects", "personal projects", "academic projects",
        "side projects", "key projects", "notable projects",
    ],
    "certifications": [
        "certifications", "certificates", "professional certifications",
        "licenses", "licenses & certifications",
        "certifications & licenses",
    ],
}


class ResumeParser:
    """Extracts structured information from PDF resumes."""

    def __init__(self) -> None:
        logger.info("ResumeParser initialised")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse(self, file_path: str) -> dict:
        """Parse a PDF resume and return structured data.

        Parameters
        ----------
        file_path:
            Absolute or relative path to a ``.pdf`` file.

        Returns
        -------
        dict
            ``{ raw_text, skills, education, experience, projects,
            certifications, programming_languages, frameworks, tools,
            summary }``
        """
        if not os.path.isfile(file_path):
            logger.error("File not found: %s", file_path)
            raise FileNotFoundError(f"Resume file not found: {file_path}")

        # Attempt primary extraction; fall back on failure.
        raw_text = self._extract_text_pymupdf(file_path)
        if not raw_text or len(raw_text.strip()) < 50:
            logger.warning(
                "PyMuPDF extraction yielded little text; "
                "falling back to pdfplumber"
            )
            raw_text = self._extract_text_pdfplumber(file_path)

        if not raw_text or len(raw_text.strip()) < 20:
            logger.error("Could not extract meaningful text from %s", file_path)
            return self._empty_result(raw_text or "")

        parsed: dict = {
            "raw_text": raw_text,
            "skills": self._extract_skills(raw_text),
            "education": self._extract_education(raw_text),
            "experience": self._extract_experience(raw_text),
            "projects": self._extract_projects(raw_text),
            "certifications": self._extract_certifications(raw_text),
            "programming_languages": self._extract_programming_languages(raw_text),
            "frameworks": self._extract_frameworks(raw_text),
            "tools": self._extract_tools(raw_text),
        }
        parsed["summary"] = self._generate_summary(parsed)

        logger.info(
            "Parsed resume: %d skills, %d education, %d experience, "
            "%d projects, %d certs, %d languages, %d frameworks, %d tools",
            len(parsed["skills"]),
            len(parsed["education"]),
            len(parsed["experience"]),
            len(parsed["projects"]),
            len(parsed["certifications"]),
            len(parsed["programming_languages"]),
            len(parsed["frameworks"]),
            len(parsed["tools"]),
        )
        return parsed

    # ------------------------------------------------------------------
    # Text extraction
    # ------------------------------------------------------------------

    def _extract_text_pymupdf(self, file_path: str) -> str:
        """Extract text from a PDF using PyMuPDF (``fitz``).

        Returns
        -------
        str
            Concatenated text from every page, or an empty string on error.
        """
        try:
            import fitz  # PyMuPDF

            pages: list[str] = []
            with fitz.open(file_path) as doc:
                for page in doc:
                    text = page.get_text("text")
                    if text:
                        pages.append(text)
            full_text = "\n".join(pages)
            logger.debug(
                "PyMuPDF extracted %d characters from %s",
                len(full_text),
                file_path,
            )
            return full_text
        except ImportError:
            logger.warning("PyMuPDF (fitz) is not installed")
            return ""
        except Exception as exc:
            logger.error("PyMuPDF extraction failed: %s", exc)
            return ""

    def _extract_text_pdfplumber(self, file_path: str) -> str:
        """Extract text from a PDF using pdfplumber (fallback).

        Returns
        -------
        str
            Concatenated text from every page, or an empty string on error.
        """
        try:
            import pdfplumber

            pages: list[str] = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        pages.append(text)
            full_text = "\n".join(pages)
            logger.debug(
                "pdfplumber extracted %d characters from %s",
                len(full_text),
                file_path,
            )
            return full_text
        except ImportError:
            logger.warning("pdfplumber is not installed")
            return ""
        except Exception as exc:
            logger.error("pdfplumber extraction failed: %s", exc)
            return ""

    # ------------------------------------------------------------------
    # Section extraction helpers
    # ------------------------------------------------------------------

    def _extract_section(
        self, text: str, section_keywords: list[str]
    ) -> str:
        """Extract the body of a resume section identified by *section_keywords*.

        The heuristic looks for a header line whose text matches one of the
        keywords, then captures everything until the next recognised section
        header (from any category) or the end of the document.

        Parameters
        ----------
        text:
            Full resume text.
        section_keywords:
            Possible header labels for the desired section.

        Returns
        -------
        str
            The text body of the section, or an empty string if not found.
        """
        # Build a combined pattern for ALL section headers (used to detect the
        # end of the current section).
        all_headers: list[str] = []
        for headers in SECTION_HEADERS.values():
            all_headers.extend(headers)
        all_headers_pattern = "|".join(
            re.escape(h) for h in sorted(all_headers, key=len, reverse=True)
        )

        for keyword in section_keywords:
            # Match the keyword at the start of a line, optionally followed by
            # a colon, dash, or whitespace.
            header_pattern = (
                rf"(?:^|\n)\s*{re.escape(keyword)}\s*[:\-]?\s*\n"
            )
            match = re.search(header_pattern, text, re.IGNORECASE)
            if match:
                start = match.end()
                # Find the next section header
                end_pattern = (
                    rf"(?:^|\n)\s*(?:{all_headers_pattern})\s*[:\-]?\s*\n"
                )
                end_match = re.search(
                    end_pattern, text[start:], re.IGNORECASE
                )
                end = start + end_match.start() if end_match else len(text)
                section_text = text[start:end].strip()
                if section_text:
                    return section_text

        return ""

    # ------------------------------------------------------------------
    # Structured field extraction
    # ------------------------------------------------------------------

    def _extract_skills(self, text: str) -> list[str]:
        """Extract a flat list of skills from the Skills section.

        Falls back to scanning the entire document for known entities when no
        explicit section is found.
        """
        section = self._extract_section(
            text, SECTION_HEADERS["skills"]
        )
        if section:
            # Skills sections are typically comma- or bullet-separated
            raw_skills = re.split(r"[,\n•·|▪►●○■\-]", section)
            skills = [s.strip() for s in raw_skills if s.strip()]
            # De-duplicate while preserving order
            seen: set[str] = set()
            unique: list[str] = []
            for s in skills:
                low = s.lower()
                if low and low not in seen:
                    seen.add(low)
                    unique.append(s)
            return unique

        # Fallback: merge programming languages + frameworks + tools
        combined = (
            self._extract_programming_languages(text)
            + self._extract_frameworks(text)
            + self._extract_tools(text)
        )
        seen_set: set[str] = set()
        result: list[str] = []
        for item in combined:
            if item.lower() not in seen_set:
                seen_set.add(item.lower())
                result.append(item)
        return result

    def _extract_education(self, text: str) -> list[dict]:
        """Extract education entries.

        Each entry is ``{ degree, institution, year, details }``.
        """
        section = self._extract_section(
            text, SECTION_HEADERS["education"]
        )
        if not section:
            return []

        entries: list[dict] = []
        # Split on double-newlines or on lines that look like a new entry
        blocks = re.split(r"\n{2,}", section)

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            lines = [ln.strip() for ln in block.split("\n") if ln.strip()]

            # Degree detection: look for common degree keywords
            degree = ""
            institution = ""
            year = ""
            details = ""

            degree_pattern = re.compile(
                r"(B\.?S\.?c?\.?|B\.?A\.?|M\.?S\.?c?\.?|M\.?A\.?|M\.?B\.?A\.?"
                r"|Ph\.?D\.?|Bachelor|Master|Doctor|Associate|Diploma"
                r"|B\.?Tech\.?|M\.?Tech\.?|B\.?E\.?|M\.?E\.?|B\.?C\.?A\.?"
                r"|M\.?C\.?A\.?)"
                r".*",
                re.IGNORECASE,
            )

            year_pattern = re.compile(
                r"((?:19|20)\d{2})\s*(?:[-–—to]+\s*(?:(?:19|20)\d{2}|present|current))?"
                r"|(?:19|20)\d{2}",
                re.IGNORECASE,
            )

            for line in lines:
                if not degree and degree_pattern.search(line):
                    degree = line
                elif not year and year_pattern.search(line):
                    yr = year_pattern.search(line)
                    if yr:
                        year = yr.group(0)
                    if not institution:
                        institution = line
                elif not institution:
                    institution = line
                else:
                    details += (" " + line) if details else line

            # If no explicit degree was detected, use the first line
            if not degree and lines:
                degree = lines[0]

            entries.append(
                {
                    "degree": degree.strip(),
                    "institution": institution.strip(),
                    "year": year.strip(),
                    "details": details.strip(),
                }
            )

        return entries

    def _extract_experience(self, text: str) -> list[dict]:
        """Extract work-experience entries.

        Each entry is ``{ title, company, duration, description }``.
        """
        section = self._extract_section(
            text, SECTION_HEADERS["experience"]
        )
        if not section:
            return []

        entries: list[dict] = []
        # Split on double-newlines
        blocks = re.split(r"\n{2,}", section)

        date_range_pattern = re.compile(
            r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
            r"[\s,]*\d{0,4}\s*[-–—to]+\s*"
            r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
            r"[\s,]*\d{0,4}|present|current|now))"
            r"|(\d{4}\s*[-–—to]+\s*(?:\d{4}|present|current|now))",
            re.IGNORECASE,
        )

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            lines = [ln.strip() for ln in block.split("\n") if ln.strip()]

            title = ""
            company = ""
            duration = ""
            description_parts: list[str] = []

            for i, line in enumerate(lines):
                date_match = date_range_pattern.search(line)
                if date_match and not duration:
                    duration = date_match.group(0).strip()
                    # The remainder of the line may be company or title
                    remainder = date_range_pattern.sub("", line).strip(" \t|,–-")
                    if remainder and not company:
                        company = remainder
                    elif remainder and not title:
                        title = remainder
                elif i == 0 and not title:
                    title = line
                elif i <= 1 and not company:
                    company = line
                else:
                    description_parts.append(line)

            if not title and lines:
                title = lines[0]

            entries.append(
                {
                    "title": title.strip(),
                    "company": company.strip(),
                    "duration": duration.strip(),
                    "description": " ".join(description_parts).strip(),
                }
            )

        return entries

    def _extract_projects(self, text: str) -> list[dict]:
        """Extract project entries.

        Each entry is ``{ name, description, technologies }``.
        """
        section = self._extract_section(
            text, SECTION_HEADERS["projects"]
        )
        if not section:
            return []

        entries: list[dict] = []
        blocks = re.split(r"\n{2,}", section)

        tech_pattern = re.compile(
            r"(?:technologies?|tech stack|tools?|built with|stack)\s*[:\-]?\s*(.+)",
            re.IGNORECASE,
        )

        for block in blocks:
            block = block.strip()
            if not block:
                continue

            lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
            name = lines[0] if lines else ""
            description_parts: list[str] = []
            technologies: list[str] = []

            for line in lines[1:]:
                tech_match = tech_pattern.search(line)
                if tech_match:
                    raw = tech_match.group(1)
                    technologies = [
                        t.strip() for t in re.split(r"[,|•·]", raw) if t.strip()
                    ]
                else:
                    description_parts.append(line)

            entries.append(
                {
                    "name": name.strip(),
                    "description": " ".join(description_parts).strip(),
                    "technologies": technologies,
                }
            )

        return entries

    def _extract_certifications(self, text: str) -> list[str]:
        """Extract a flat list of certification names."""
        section = self._extract_section(
            text, SECTION_HEADERS["certifications"]
        )
        if not section:
            return []

        raw = re.split(r"[\n•·▪►●○■]", section)
        certs = [c.strip(" \t-–—") for c in raw if c.strip(" \t-–—")]
        return certs

    # ------------------------------------------------------------------
    # Known-entity matching
    # ------------------------------------------------------------------

    def _match_known_entities(
        self, text: str, known: set[str]
    ) -> list[str]:
        """Return entities from *known* that appear in *text* (case-insensitive).

        Multi-word entities are matched with word boundaries; single-word
        entities are additionally checked against a word-tokenised version of
        the text for precision.
        """
        text_lower = text.lower()
        found: list[str] = []
        found_lower: set[str] = set()

        # Sort by length descending so longer matches take priority
        for entity in sorted(known, key=len, reverse=True):
            entity_lower = entity.lower()
            if entity_lower in found_lower:
                continue

            # Build a regex with word boundaries for precision
            escaped = re.escape(entity_lower)
            pattern = rf"(?<![a-zA-Z]){escaped}(?![a-zA-Z])"
            if re.search(pattern, text_lower):
                found.append(entity)  # preserve original casing from set
                found_lower.add(entity_lower)

        # Title-case the results for consistent presentation
        return [e.title() if len(e) > 2 else e.upper() for e in found]

    def _extract_programming_languages(self, text: str) -> list[str]:
        """Extract programming languages mentioned in the resume."""
        return self._match_known_entities(text, PROGRAMMING_LANGUAGES)

    def _extract_frameworks(self, text: str) -> list[str]:
        """Extract frameworks / libraries mentioned in the resume."""
        return self._match_known_entities(text, FRAMEWORKS)

    def _extract_tools(self, text: str) -> list[str]:
        """Extract developer tools / platforms mentioned in the resume."""
        return self._match_known_entities(text, TOOLS)

    # ------------------------------------------------------------------
    # Summary generation
    # ------------------------------------------------------------------

    def _generate_summary(self, parsed_data: dict) -> str:
        """Build a concise natural-language summary of the parsed resume.

        The summary highlights skills, experience, and education so that
        downstream services (e.g. RAG, question generation) have a quick
        overview.
        """
        parts: list[str] = []

        # Languages & frameworks
        langs = parsed_data.get("programming_languages", [])
        frameworks = parsed_data.get("frameworks", [])
        if langs:
            parts.append(f"Programming languages: {', '.join(langs)}.")
        if frameworks:
            parts.append(f"Frameworks and libraries: {', '.join(frameworks)}.")

        # Tools
        tools = parsed_data.get("tools", [])
        if tools:
            parts.append(f"Tools and platforms: {', '.join(tools)}.")

        # Skills (if extracted separately)
        skills = parsed_data.get("skills", [])
        if skills:
            # Only show skills not already covered above
            covered = {s.lower() for s in langs + frameworks + tools}
            remaining = [s for s in skills if s.lower() not in covered]
            if remaining:
                parts.append(f"Additional skills: {', '.join(remaining[:15])}.")

        # Education
        education = parsed_data.get("education", [])
        if education:
            edu_strs: list[str] = []
            for edu in education[:3]:
                degree = edu.get("degree", "")
                inst = edu.get("institution", "")
                if degree or inst:
                    edu_strs.append(f"{degree} from {inst}".strip(" from "))
            if edu_strs:
                parts.append(f"Education: {'; '.join(edu_strs)}.")

        # Experience
        experience = parsed_data.get("experience", [])
        if experience:
            exp_strs: list[str] = []
            for exp in experience[:3]:
                title = exp.get("title", "")
                company = exp.get("company", "")
                if title or company:
                    exp_strs.append(f"{title} at {company}".strip(" at "))
            if exp_strs:
                parts.append(f"Experience: {'; '.join(exp_strs)}.")

        # Projects
        projects = parsed_data.get("projects", [])
        if projects:
            proj_names = [p.get("name", "") for p in projects[:5] if p.get("name")]
            if proj_names:
                parts.append(f"Notable projects: {', '.join(proj_names)}.")

        # Certifications
        certs = parsed_data.get("certifications", [])
        if certs:
            parts.append(f"Certifications: {', '.join(certs[:5])}.")

        return " ".join(parts) if parts else "No structured information could be extracted from this resume."

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _empty_result(raw_text: str) -> dict:
        """Return the default (empty) parsed-resume structure."""
        return {
            "raw_text": raw_text,
            "skills": [],
            "education": [],
            "experience": [],
            "projects": [],
            "certifications": [],
            "programming_languages": [],
            "frameworks": [],
            "tools": [],
            "summary": "Unable to parse resume content.",
        }
