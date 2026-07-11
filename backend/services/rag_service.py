"""
RAG (Retrieval-Augmented Generation) Service

Indexes parsed resumes into ChromaDB and retrieves contextually relevant
chunks at query time so that the Granite model can generate personalised
interview questions grounded in the candidate's actual background.
"""

from typing import Optional

from backend.config import get_settings
from backend.services.logger import get_logger
from backend.services.utils import generate_uuid
from backend.services.vector_store import VectorStore

logger = get_logger(__name__)


class RAGService:
    """Orchestrates resume indexing and context retrieval over ChromaDB."""

    def __init__(self, vector_store: VectorStore) -> None:
        """Create the service with a pre-initialised :class:`VectorStore`.

        Parameters
        ----------
        vector_store:
            An already-constructed ``VectorStore`` instance.
        """
        self._vector_store = vector_store
        self.settings = get_settings()
        logger.info("RAGService initialised")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def index_resume(self, resume_id: str, parsed_resume: dict) -> bool:
        """Chunk a parsed resume, embed it, and store it in ChromaDB.

        The collection name follows the convention ``resume_{resume_id}``.
        If a collection for this resume already exists it will be deleted
        first (full re-index).

        Parameters
        ----------
        resume_id:
            Unique identifier for this resume.
        parsed_resume:
            The dict returned by :class:`ResumeParser.parse`.

        Returns
        -------
        bool
            ``True`` on success, ``False`` on failure.
        """
        collection_name = self._collection_name(resume_id)

        try:
            # Clear any previous index for this resume
            if self._vector_store.collection_exists(collection_name):
                self._vector_store.delete_collection(collection_name)
                logger.info(
                    "Deleted existing collection '%s' for re-indexing",
                    collection_name,
                )

            # Build chunks with metadata
            chunks = self._create_resume_chunks(parsed_resume)

            if not chunks:
                logger.warning(
                    "No chunks generated for resume '%s'; nothing to index",
                    resume_id,
                )
                return False

            # Flatten into parallel lists for the vector store
            documents: list[str] = []
            metadatas: list[dict] = []
            ids: list[str] = []

            for idx, (text, meta) in enumerate(chunks):
                # Add resume-level identifiers to each metadata dict
                meta["resume_id"] = resume_id
                meta["chunk_index"] = idx

                documents.append(text)
                metadatas.append(meta)
                ids.append(f"{resume_id}_chunk_{idx}")

            self._vector_store.add_documents(
                collection_name=collection_name,
                documents=documents,
                metadatas=metadatas,
                ids=ids,
            )

            logger.info(
                "Indexed %d chunks for resume '%s' into collection '%s'",
                len(documents),
                resume_id,
                collection_name,
            )
            return True

        except Exception as exc:
            logger.error(
                "Failed to index resume '%s': %s", resume_id, exc
            )
            return False

    def retrieve_context(
        self,
        resume_id: str,
        query: str,
        n_results: int = 5,
    ) -> str:
        """Query ChromaDB for the most relevant resume chunks.

        Parameters
        ----------
        resume_id:
            Resume whose collection to search.
        query:
            Natural-language query (e.g. the job role or a topic).
        n_results:
            Maximum number of chunks to return.

        Returns
        -------
        str
            The concatenated text of the top-matching chunks, separated by
            double newlines.  Returns an empty string when nothing is found.
        """
        collection_name = self._collection_name(resume_id)

        try:
            results = self._vector_store.query(
                collection_name=collection_name,
                query_text=query,
                n_results=n_results,
            )

            docs = results.get("documents", [[]])[0]
            if not docs:
                logger.debug(
                    "No context retrieved for resume '%s' with query '%s'",
                    resume_id,
                    query,
                )
                return ""

            context = "\n\n".join(docs)
            logger.debug(
                "Retrieved %d chunks (%d chars) for resume '%s'",
                len(docs),
                len(context),
                resume_id,
            )
            return context

        except Exception as exc:
            logger.error(
                "Context retrieval failed for resume '%s': %s",
                resume_id,
                exc,
            )
            return ""

    def query(self, query: str, resume_id: str, top_k: int = 5) -> str:
        """Compatibility wrapper used by the interview engine."""
        return self.retrieve_context(
            resume_id=resume_id,
            query=query,
            n_results=top_k,
        )

    # ------------------------------------------------------------------
    # Chunking helpers
    # ------------------------------------------------------------------

    def _create_resume_chunks(
        self, parsed_resume: dict
    ) -> list[tuple[str, dict]]:
        """Convert a parsed resume into a list of ``(text, metadata)`` tuples.

        Each logical section of the resume is chunked independently so that
        metadata can record which section a chunk belongs to.

        Parameters
        ----------
        parsed_resume:
            The dict returned by :class:`ResumeParser.parse`.

        Returns
        -------
        list[tuple[str, dict]]
            A list of ``(chunk_text, metadata_dict)`` pairs.
        """
        chunks: list[tuple[str, dict]] = []
        chunk_size = self.settings.CHUNK_SIZE
        overlap = self.settings.CHUNK_OVERLAP

        # --- Summary ---
        summary = parsed_resume.get("summary", "")
        if summary:
            for chunk in self._chunk_text(summary, chunk_size, overlap):
                chunks.append((chunk, {"section": "summary"}))

        # --- Skills ---
        skills = parsed_resume.get("skills", [])
        if skills:
            skills_text = "Skills: " + ", ".join(skills)
            for chunk in self._chunk_text(skills_text, chunk_size, overlap):
                chunks.append((chunk, {"section": "skills"}))

        # --- Programming languages ---
        langs = parsed_resume.get("programming_languages", [])
        if langs:
            langs_text = "Programming languages: " + ", ".join(langs)
            for chunk in self._chunk_text(langs_text, chunk_size, overlap):
                chunks.append((chunk, {"section": "programming_languages"}))

        # --- Frameworks ---
        frameworks = parsed_resume.get("frameworks", [])
        if frameworks:
            fw_text = "Frameworks and libraries: " + ", ".join(frameworks)
            for chunk in self._chunk_text(fw_text, chunk_size, overlap):
                chunks.append((chunk, {"section": "frameworks"}))

        # --- Tools ---
        tools = parsed_resume.get("tools", [])
        if tools:
            tools_text = "Tools and platforms: " + ", ".join(tools)
            for chunk in self._chunk_text(tools_text, chunk_size, overlap):
                chunks.append((chunk, {"section": "tools"}))

        # --- Education ---
        education = parsed_resume.get("education", [])
        for idx, edu in enumerate(education):
            parts = [
                edu.get("degree", ""),
                edu.get("institution", ""),
                edu.get("year", ""),
                edu.get("details", ""),
            ]
            edu_text = " | ".join(p for p in parts if p)
            if edu_text:
                for chunk in self._chunk_text(edu_text, chunk_size, overlap):
                    chunks.append(
                        (chunk, {"section": "education", "entry_index": idx})
                    )

        # --- Experience ---
        experience = parsed_resume.get("experience", [])
        for idx, exp in enumerate(experience):
            parts = [
                f"Title: {exp.get('title', '')}",
                f"Company: {exp.get('company', '')}",
                f"Duration: {exp.get('duration', '')}",
                exp.get("description", ""),
            ]
            exp_text = " | ".join(p for p in parts if p.split(":", 1)[-1].strip())
            if exp_text:
                for chunk in self._chunk_text(exp_text, chunk_size, overlap):
                    chunks.append(
                        (chunk, {"section": "experience", "entry_index": idx})
                    )

        # --- Projects ---
        projects = parsed_resume.get("projects", [])
        for idx, proj in enumerate(projects):
            parts = [
                f"Project: {proj.get('name', '')}",
                proj.get("description", ""),
            ]
            techs = proj.get("technologies", [])
            if techs:
                parts.append(f"Technologies: {', '.join(techs)}")
            proj_text = " | ".join(p for p in parts if p.split(":", 1)[-1].strip())
            if proj_text:
                for chunk in self._chunk_text(proj_text, chunk_size, overlap):
                    chunks.append(
                        (chunk, {"section": "projects", "entry_index": idx})
                    )

        # --- Certifications ---
        certs = parsed_resume.get("certifications", [])
        if certs:
            certs_text = "Certifications: " + ", ".join(certs)
            for chunk in self._chunk_text(certs_text, chunk_size, overlap):
                chunks.append((chunk, {"section": "certifications"}))

        # --- Raw text (catch-all) ---
        raw_text = parsed_resume.get("raw_text", "")
        if raw_text and not chunks:
            # Only fall back to raw text if no structured chunks were produced
            for chunk in self._chunk_text(raw_text, chunk_size, overlap):
                chunks.append((chunk, {"section": "raw"}))

        return chunks

    def _chunk_text(
        self,
        text: str,
        chunk_size: int,
        overlap: int,
    ) -> list[str]:
        """Split *text* into overlapping chunks.

        Splitting prefers sentence boundaries (``". "``, ``"\\n"``) when
        possible; otherwise it falls back to a hard character-level split.

        Parameters
        ----------
        text:
            The text to chunk.
        chunk_size:
            Maximum number of characters per chunk.
        overlap:
            Number of overlapping characters between consecutive chunks.

        Returns
        -------
        list[str]
            Non-empty chunks.
        """
        text = text.strip()
        if not text:
            return []

        if len(text) <= chunk_size:
            return [text]

        chunks: list[str] = []
        start = 0

        while start < len(text):
            end = start + chunk_size

            if end >= len(text):
                # Final chunk – take the rest
                chunk = text[start:].strip()
                if chunk:
                    chunks.append(chunk)
                break

            # Try to split at a sentence boundary within the last 20 % of
            # the chunk to avoid cutting mid-sentence.
            boundary_zone_start = start + int(chunk_size * 0.8)
            candidate = text[boundary_zone_start:end]

            # Prefer newline, then period-space, then comma-space
            best_break = -1
            for sep in ["\n", ". ", ", ", " "]:
                idx = candidate.rfind(sep)
                if idx != -1:
                    best_break = boundary_zone_start + idx + len(sep)
                    break

            if best_break > start:
                end = best_break

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            # Advance start, accounting for overlap
            start = end - overlap if overlap < (end - start) else end

        return chunks

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _collection_name(resume_id: str) -> str:
        """Derive the ChromaDB collection name for a given resume."""
        # ChromaDB collection names must match [a-zA-Z0-9_-]{3,63}
        safe_id = resume_id.replace("-", "_").replace(" ", "_")
        name = f"resume_{safe_id}"
        # Truncate to 63 chars if needed
        return name[:63]
