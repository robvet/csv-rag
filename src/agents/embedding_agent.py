"""
Embedding Agent - Vector Transformation

ARCHITECTURE PATTERN: AI Service Adapter
This agent acts as the gateway to Azure OpenAI. It transforms natural language 
text (from the Chunker) into numerical vectors (embeddings). These vectors 
capture the "meaning" of the text, allowing for Semantic Search (finding 
concepts rather than just matching keywords).

BENEFIT: Decouples the pipeline from the specific LLM provider.
"""

import logging
from typing import Optional, List
from openai import AzureOpenAI
from ..models import Document
from ..configuration.config import OpenAISettings
from src.core.interfaces import IEmbeddingService

# Configure specialized logging for the Azure SDK to capture HTTP wire traffic.
# This is invaluable for debugging 403 or 404 errors in production.
azure_logger = logging.getLogger('azure')
azure_logger.setLevel(logging.DEBUG)

class EmbeddingAgent(IEmbeddingService):
    """
    Orchestrates the generation of vector embeddings for document chunks.
    
    DESIGN PATTERN: Managed Identity (Keyless) Authentication
    This agent uses 'DefaultAzureCredential' and a 'token_provider' instead of 
    static API keys. This is the recommended security pattern for Azure, 
    as it eliminates the risk of key leakage from environment variables.
    """

    def __init__(self, settings: OpenAISettings):
        """
        Initialize the agent with OpenAI/LLM settings from Pydantic.
        """
        self._settings = settings
        self._client: Optional[AzureOpenAI] = None

    def _get_client(self) -> AzureOpenAI:
        """
        Internal helper to manage the OpenAI SDK lifecycle via JIT loading.
        
        LOGIC NOTE: JIT Token Provider
        We use 'get_bearer_token_provider' which handles automatic token 
        refreshing for Azure AD. The client never sees a password; it only 
        sees short-lived (60 min) bearer tokens.
        """
        if self._client:
            return self._client
            
        try:
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider
            
            # Step 1: Create a token provider targeting the Cognitive Services scope.
            token_provider = get_bearer_token_provider(
                DefaultAzureCredential(), 
                "https://cognitiveservices.azure.com/.default"
            )

            # Step 2: Initialize the client using the token provider.
            # We explicitly set the api_version to ensure compatibility with 
            # Azure OpenAI's specific REST API schema.
            self._client = AzureOpenAI(
                azure_ad_token_provider=token_provider,
                api_version="2023-05-15",
                azure_endpoint=self._settings.azure_endpoint
            )
            return self._client
        except Exception as e:
            logging.error(f"Failed to initialize AzureOpenAI client: {e}")
            raise

    def embed(self, doc: Document):
        """
        Retrieves embeddings for all chunks in the document using a batch request.
        
        ARCHITECTURE: Vectorization Batching
        To minimize network latency and API costs, we send all chunks in a 
        single request. The OpenAI API processes them in parallel and 
        returns the results in the same order as the input.
        """
        if not doc.chunks:
            logging.info("   [Embed] No chunks to process. Skipping.")
            return

        logging.info(f"   [Embed] Generating vectors for {len(doc.chunks)} chunks")
        try:
            client = self._get_client()
            
            # Map chunk contents to a simple list of strings for the API
            texts = [c.content for c in doc.chunks]
            
            # Execute the batch request
            # 'model' here refers to the Azure Deployment name (e.g., 'text-embedding-3-small')
            response = client.embeddings.create(
                input=texts,
                model=self._settings.embedding_deployment
            )

            # LOGIC NOTE: Result Mapping
            # We iterate through the response and map the vectors back to our 
            # internal 'Chunk' models. The order is guaranteed by the API.
            for i, data in enumerate(response.data):
                doc.chunks[i].embedding = data.embedding
                
            logging.debug(f"      Successfully received {len(response.data)} vectors.")
                
        except Exception as e:
            # ERROR PATTERN: Verbose Diagnostics
            # Azure OpenAI errors (like Content Filtering or Rate Limits) can be 
            # buried in the response body. We explicitly check for 'e.response.text' 
            # to surface the detailed "why" for the operator.
            error_msg = f"Embedding Agent failed: {str(e)}"
            if hasattr(e, 'response') and hasattr(e.response, 'text'):
                error_msg += f" | Response: {e.response.text}"
            
            logging.error(error_msg)
            raise Exception(error_msg)

    async def embed_text(self, text: str) -> List[float]:
        """
        Retrieves a vector for a single string. Used primarily for RAG queries.
        """
        try:
            client = self._get_client()
            # Note: In a fully async pipeline, you would use AsyncAzureOpenAI.
            # For simplicity here, we are wrapping the sync call.
            response = client.embeddings.create(
                input=[text],
                model=self._settings.embedding_deployment
            )
            return response.data[0].embedding
        except Exception as e:
            logging.error(f"Embedding single text failed: {e}")
            raise
