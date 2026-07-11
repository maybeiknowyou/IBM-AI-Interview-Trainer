"""
Vector Store Service

Manages ChromaDB collections for document embeddings.  Uses a persistent
client so that indexed data survives application restarts, and a
SentenceTransformer embedding function for dense retrieval.
"""

import os
from typing import Optional

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from backend.config import get_settings
from backend.services.logger import get_logger

logger = get_logger(__name__)


class VectorStore:
    """Thin wrapper around ChromaDB's ``PersistentClient``.

    Provides collection management, document insertion, querying, and
    deletion with consistent error handling and logging.
    """

    def __init__(self) -> None:
        """Initialise the persistent ChromaDB client and embedding function."""
        self.settings = get_settings()

        # Ensure the persistence directory exists
        persist_dir = self.settings.CHROMA_PERSIST_DIR
        os.makedirs(persist_dir, exist_ok=True)

        try:
            self._client = chromadb.PersistentClient(path=persist_dir)
            logger.info(
                "ChromaDB PersistentClient initialised at %s", persist_dir
            )
        except Exception as exc:
            logger.error("Failed to initialise ChromaDB client: %s", exc)
            raise RuntimeError(
                f"ChromaDB initialisation failed: {exc}"
            ) from exc

        # Shared embedding function for every collection
        try:
            self._embedding_fn = SentenceTransformerEmbeddingFunction(
                model_name=self.settings.EMBEDDING_MODEL,
            )
            logger.info(
                "SentenceTransformer embedding function loaded (model=%s)",
                self.settings.EMBEDDING_MODEL,
            )
        except Exception as exc:
            logger.error("Failed to load embedding model: %s", exc)
            raise RuntimeError(
                f"Embedding model loading failed: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Collection management
    # ------------------------------------------------------------------

    def create_collection(self, collection_name: str) -> chromadb.Collection:
        """Create a **new** collection.

        If the collection already exists ChromaDB will raise; use
        :pymeth:`get_or_create_collection` for an idempotent operation.

        Parameters
        ----------
        collection_name:
            Unique name for the collection.

        Returns
        -------
        chromadb.Collection
        """
        try:
            collection = self._client.create_collection(
                name=collection_name,
                embedding_function=self._embedding_fn,
            )
            logger.info("Created collection: %s", collection_name)
            return collection
        except Exception as exc:
            logger.error(
                "Failed to create collection '%s': %s",
                collection_name,
                exc,
            )
            raise

    def get_or_create_collection(
        self, collection_name: str
    ) -> chromadb.Collection:
        """Get an existing collection or create one if it does not exist.

        Parameters
        ----------
        collection_name:
            Name of the collection.

        Returns
        -------
        chromadb.Collection
        """
        try:
            collection = self._client.get_or_create_collection(
                name=collection_name,
                embedding_function=self._embedding_fn,
            )
            logger.debug(
                "Got or created collection: %s (count=%d)",
                collection_name,
                collection.count(),
            )
            return collection
        except Exception as exc:
            logger.error(
                "Failed to get/create collection '%s': %s",
                collection_name,
                exc,
            )
            raise

    def collection_exists(self, collection_name: str) -> bool:
        """Check whether a collection with the given name already exists.

        Returns
        -------
        bool
        """
        try:
            existing = [c.name for c in self._client.list_collections()]
            return collection_name in existing
        except Exception as exc:
            logger.error(
                "Error checking collection existence for '%s': %s",
                collection_name,
                exc,
            )
            return False

    def delete_collection(self, collection_name: str) -> None:
        """Delete a collection by name.

        No error is raised if the collection does not exist.
        """
        try:
            self._client.delete_collection(name=collection_name)
            logger.info("Deleted collection: %s", collection_name)
        except ValueError:
            # ChromaDB raises ValueError when the collection doesn't exist
            logger.warning(
                "Collection '%s' does not exist; nothing to delete",
                collection_name,
            )
        except Exception as exc:
            logger.error(
                "Failed to delete collection '%s': %s",
                collection_name,
                exc,
            )
            raise

    # ------------------------------------------------------------------
    # Document operations
    # ------------------------------------------------------------------

    def add_documents(
        self,
        collection_name: str,
        documents: list[str],
        metadatas: list[dict],
        ids: list[str],
    ) -> None:
        """Add (or upsert) documents into a collection.

        Parameters
        ----------
        collection_name:
            Target collection (will be created if missing).
        documents:
            The raw text chunks to embed and store.
        metadatas:
            Per-document metadata dicts.
        ids:
            Unique identifiers for each document.  Existing ids are
            overwritten (upsert behaviour).
        """
        if not documents:
            logger.warning("add_documents called with an empty document list")
            return

        if len(documents) != len(metadatas) or len(documents) != len(ids):
            raise ValueError(
                f"Length mismatch: documents={len(documents)}, "
                f"metadatas={len(metadatas)}, ids={len(ids)}"
            )

        try:
            collection = self.get_or_create_collection(collection_name)
            # Use upsert to handle re-indexing gracefully
            collection.upsert(
                documents=documents,
                metadatas=metadatas,
                ids=ids,
            )
            logger.info(
                "Upserted %d documents into collection '%s'",
                len(documents),
                collection_name,
            )
        except Exception as exc:
            logger.error(
                "Failed to add documents to '%s': %s",
                collection_name,
                exc,
            )
            raise

    def query(
        self,
        collection_name: str,
        query_text: str,
        n_results: int = 5,
    ) -> dict:
        """Query a collection for the most relevant documents.

        Parameters
        ----------
        collection_name:
            The collection to search.
        query_text:
            Natural-language query.
        n_results:
            Maximum number of results to return.

        Returns
        -------
        dict
            Raw ChromaDB query result with keys ``ids``, ``documents``,
            ``metadatas``, ``distances``.  All values are nested lists
            (one inner list per query).
        """
        try:
            collection = self.get_or_create_collection(collection_name)

            # Clamp n_results to the collection size to avoid ChromaDB errors
            count = collection.count()
            if count == 0:
                logger.warning(
                    "Collection '%s' is empty; returning no results",
                    collection_name,
                )
                return {
                    "ids": [[]],
                    "documents": [[]],
                    "metadatas": [[]],
                    "distances": [[]],
                }

            effective_n = min(n_results, count)

            results = collection.query(
                query_texts=[query_text],
                n_results=effective_n,
            )
            logger.debug(
                "Query on '%s' returned %d results",
                collection_name,
                len(results.get("ids", [[]])[0]),
            )
            return results
        except Exception as exc:
            logger.error(
                "Query failed on collection '%s': %s",
                collection_name,
                exc,
            )
            return {
                "ids": [[]],
                "documents": [[]],
                "metadatas": [[]],
                "distances": [[]],
            }
