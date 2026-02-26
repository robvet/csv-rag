"""
Search Agent - Hybrid Document Retrieval

ARCHITECTURE PATTERN: Knowledge Retriever
This agent coordinates the retrieval of relevant document chunks from Azure AI 
Search. It uses the EmbeddingAgent to vectorize the intent and then performs 
a "Hybrid" search, combining traditional keyword matching with modern vector 
similarity.

BENEFIT: Provides the most relevant "Evidence" to the completion model, 
ensuring the final answer is grounded in the ingested truth.
"""

import logging
from typing import List, Optional
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

from ..models import SearchResult
from ..configuration.config import AzureSearchSettings
from .embedding_agent import EmbeddingAgent

class SearchAgent:
    """
    Executes hybrid queries against the Azure AI Search sink.
    """

    def __init__(self, settings: AzureSearchSettings, embedding_agent: EmbeddingAgent):
        self._settings = settings
        self._embedding_agent = embedding_agent
        self._cred = AzureKeyCredential(settings.api_key)
        self._client: Optional[SearchClient] = None

    def _get_client(self) -> SearchClient:
        """Lazy-load the Search Data-plane Client."""
        if not self._client:
            self._client = SearchClient(
                self._settings.endpoint, 
                self._settings.index_name, 
                self._cred
            )
        return self._client

    def execute_search(self, intent: str, top_n: int = 5) -> List[SearchResult]:
        """
        Performs a hybrid search and returns a list of SearchResult objects.
        """
        logging.info(f"   [Search] Fetching top {top_n} results for intent: '{intent}'")
        
        try:
            # 1. Vectorize the intent
            vector = self._embedding_agent.embed_text(intent)
            
            # 2. Build the Hybrid Query
            # We use 'VectorizedQuery' for the semantic part and the 'intent' string 
            # as the search text for the BM25 (keyword) part.
            client = self._get_client()
            
            vector_query = VectorizedQuery(
                vector=vector, 
                k_nearest_neighbors=top_n, 
                fields="embedding"
            )

            results = client.search(
                search_text=intent,
                vector_queries=[vector_query],
                select=["id", "content", "title", "author", "source_url", "heading"],
                top=top_n
            )

            # 3. Map to internal models
            results_list = []
            for r in results:
                results_list.append(SearchResult(
                    id=r.get("id"),
                    content=r.get("content"),
                    score=r.get("@search.score"),
                    title=r.get("title", "Untitled"),
                    author=r.get("author", "Unknown"),
                    heading=r.get("heading"),
                    source_url=r.get("source_url")
                ))

            logging.debug(f"      Retrieved {len(results_list)} results.")
            return results_list

        except Exception as e:
            logging.error(f"Search Agent failed: {e}")
            return []
