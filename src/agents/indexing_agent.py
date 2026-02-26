"""
Indexing Agent - AI Search Synchronization

ARCHITECTURE PATTERN: Sink / Data Persistence Agent
This is the final stage of the pipeline. It transforms our internal 'Document' 
object and its 'Chunks' into the specific JSON schema required by Azure AI Search. 

DESIGN PATTERN: Idempotent Initialization
The agent ensures that the search index exists with the correct schema before 
attempting to upload data. This makes the pipeline "self-healing" and eliminates 
manual infrastructure setup.
"""

import logging
from datetime import datetime, timezone
from typing import Optional
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchIndex, SearchField, SearchFieldDataType, SimpleField, 
    SearchableField, VectorSearch, HnswAlgorithmConfiguration, VectorSearchProfile
)
from ..models import Document
from ..configuration.config import AzureSearchSettings
from src.core.interfaces import ISearchIndex
from typing import List, Dict, Any

class IndexingAgent(ISearchIndex):
    """
    Manages the lifecycle of document chunks within Azure AI Search.
    """

    def __init__(self, settings: AzureSearchSettings):
        """
        Initialize the agent with Search service settings from Pydantic.
        """
        self._settings = settings
        # We use Key-based authentication for the Search Service.
        self._cred = AzureKeyCredential(settings.api_key)
        self._search_client: Optional[SearchClient] = None
        self._index_client: Optional[SearchIndexClient] = None

    def _get_search_client(self) -> SearchClient:
        """
        Lazy-load the Data-plane Client (used for uploading/querying docs).
        """
        if not self._search_client:
            self._search_client = SearchClient(
                self._settings.endpoint, 
                self._settings.index_name, 
                self._cred
            )
        return self._search_client

    def _get_index_client(self) -> SearchIndexClient:
        """
        Lazy-load the Management-plane Client (used for schema/index changes).
        """
        if not self._index_client:
            self._index_client = SearchIndexClient(
                self._settings.endpoint, 
                self._cred
            )
        return self._index_client

    def index(self, doc: Document):
        """
        Finalizes the pipeline by syncing chunks to the cloud.
        
        ARCHITECTURE: Hybrid Search Enablement
        Each chunk is uploaded with its 'embedding' vector. This allows the 
        final UI application to perform 'Hybrid Search'—combining BM25 keyword 
        matching with Vector semantic matching for superior relevance.
        """
        logging.info(f"   [Index] Syncing {len(doc.chunks)} chunks to Azure AI Search")
        try:
            # 1. Schema Guard: Ensures the environment is ready for data.
            self._ensure_index()

            if not doc.chunks:
                logging.warning(f"      No chunks found for {doc.id}. Skipping upload.")
                return

            # 2. PRUNING LOGIC: Determine the 'Effective Date'
            # We prioritize explicit metadata ('date'), then blob creation date, 
            # and finally the current time. This ensures our 4-5 month pruning 
            # cycle is based on the actual age of the content.
            effective_date = doc.metadata.get('date') or doc.metadata.get('created_date') or datetime.now(timezone.utc)
            
            # Ensure the date is in the ISO format required by Azure Search
            if isinstance(effective_date, datetime):
                effective_date = effective_date.isoformat()

            # 3. Payload Construction
            # We map our enriched 'Chunk' model to the expanded search schema.
            payload = [{
                "id": c.id,
                "parentId": c.document_id,
                "title": doc.metadata.get('title') or "Untitled",
                "content": c.content,
                "heading": c.heading,
                "embedding": c.embedding,
                
                # Metadata & Filtering
                "author": doc.metadata.get('author') or "Unknown",
                "tags": doc.metadata.get('tags', []),
                "effective_date": effective_date,
                
                # Traceability
                "source_file": doc.source_path,
                "source_url": doc.metadata.get('url') or doc.metadata.get('source'),
                
                # Linked List (Context Windows)
                "previous_chunk_id": c.previous_chunk_id,
                "next_chunk_id": c.next_chunk_id,
                "content_length": c.content_length
            } for c in doc.chunks]

            # 4. Batch Upload
            client = self._get_search_client()
            result = client.upload_documents(payload)
            
            success_count = sum(1 for r in result if r.succeeded)
            logging.info(f"      Successfully indexed {success_count}/{len(payload)} chunks.")
            
        except Exception as e:
            logging.error(f"Critical failure in IndexingAgent: {e}")
            raise Exception(f"Indexing Agent failed: {str(e)}")

    async def index_records(self, records: List[Dict[str, Any]]) -> bool:
        """
        Pushes a batch of formatted records to the search index.
        """
        try:
            self._ensure_index()
            client = self._get_search_client()
            result = client.upload_documents(records)
            success_count = sum(1 for r in result if r.succeeded)
            logging.info(f"      Successfully indexed {success_count}/{len(records)} records.")
            return success_count == len(records)
        except Exception as e:
            logging.error(f"Critical failure in IndexingAgent: {e}")
            return False

    async def search(self, query_vector: List[float], keyword_query: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Performs a hybrid search (vector + keyword).
        """
        # Placeholder for search implementation
        pass

    def _ensure_index(self):
        """
        Internal schema management logic.
        
        LOGIC NOTE: Vector Configuration (HNSW)
        We configure the 'embedding' field to use HNSW (Hierarchical Navigable 
        Small World). This is the industry-standard algorithm for performing 
        nearest-neighbor lookups in milliseconds across millions of vectors.
        """
        try:
            client = self._get_index_client()
            
            # Check if index already exists to avoid redundant 'create' calls.
            indices = list(client.list_index_names())
            if self._settings.index_name in indices:
                return

            logging.info(f"      Index '{self._settings.index_name}' not found. Creating...")
            
            # Define the Search Schema
            fields = [
                SimpleField(name="id", type=SearchFieldDataType.String, key=True),
                SimpleField(name="parentId", type=SearchFieldDataType.String, filterable=True),
                SearchableField(name="title", type=SearchFieldDataType.String),
                SearchableField(name="content", type=SearchFieldDataType.String),
                SearchableField(name="heading", type=SearchFieldDataType.String),
                
                # Metadata & Filtering
                SearchableField(name="author", type=SearchFieldDataType.String, filterable=True),
                SearchField(name="tags", type=SearchFieldDataType.Collection(SearchFieldDataType.String), filterable=True, facetable=True),
                
                # Pruning logic: This is the 'effective' date for timely cleanup.
                SimpleField(name="effective_date", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
                
                # Traceability
                SimpleField(name="source_file", type=SearchFieldDataType.String),
                SimpleField(name="source_url", type=SearchFieldDataType.String),
                
                # Linked List (Context Windows for RAG)
                SimpleField(name="previous_chunk_id", type=SearchFieldDataType.String),
                SimpleField(name="next_chunk_id", type=SearchFieldDataType.String),
                SimpleField(name="content_length", type=SearchFieldDataType.Int32),

                # The Vector Field: must match the dimensions of text-embedding-3-small (1536)
                # LOGIC NOTE: hidden=False
                # By setting hidden=False, we make the field 'retrievable'. This is 
                # invaluable for debugging and verification, although in production 
                # UI apps we usually hide it to save bandwidth.
                SearchField(
                    name="embedding", 
                    type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                    vector_search_dimensions=1536, 
                    vector_search_profile_name="my-profile",
                    hidden=False
                )
            ]

            # Vector Search Profile linking the HNSW algorithm to our field.
            vector_search = VectorSearch(
                algorithms=[
                    HnswAlgorithmConfiguration(name="my-hnsw")
                ],
                profiles=[
                    VectorSearchProfile(
                        name="my-profile", 
                        algorithm_configuration_name="my-hnsw"
                    )
                ]
            )

            index_schema = SearchIndex(
                name=self._settings.index_name, 
                fields=fields, 
                vector_search=vector_search
            )
            
            # Commit the schema to Azure
            client.create_index(index_schema)
            logging.info(f"      Index '{self._settings.index_name}' created successfully.")
            
        except Exception as e:
            logging.error(f"Schema creation failed: {e}")
            raise Exception(f"Index creation failed: {str(e)}")
