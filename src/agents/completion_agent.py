"""
Completion Agent - RAG Synthesis & Grounding

ARCHITECTURE PATTERN: Response Synthesizer
This is the "Mouth" of the RAG pipeline. It takes the retrieved evidence 
(from the SearchAgent) and combines it with the user's query. It is 
explicitly instructed to blend search data with its own high-value, 
accurate "training" knowledge.

BENEFIT: Generates response that are both grounded in private data and 
enriched by the model's broader understanding of the world.
"""

import logging
from typing import List, Optional
from openai import AzureOpenAI
from ..models import SearchResult
from ..configuration.config import OpenAISettings

class CompletionAgent:
    """
    Synthesizes search results into a detailed markdown response.
    """

    def __init__(self, settings: OpenAISettings):
        self._settings = settings
        self._client: Optional[AzureOpenAI] = None

    def _get_client(self) -> AzureOpenAI:
        """Lazy-load the OpenAI Client via Managed Identity."""
        if self._client:
            return self._client
            
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        
        token_provider = get_bearer_token_provider(
            DefaultAzureCredential(), 
            "https://cognitiveservices.azure.com/.default"
        )

        # LOGIC: Endpoint Normalization
        # Azure OpenAI SDK expects the base URL (e.g. https://resourcename.openai.azure.com/)
        # If the user provides the full completions endpoint, we strip the suffix to avoid 404s.
        endpoint = self._settings.azure_endpoint.rstrip("/")
        if endpoint.endswith("/openai/v1"):
            endpoint = endpoint[:-10]
        elif endpoint.endswith("/openai"):
            endpoint = endpoint[:-7]

        self._client = AzureOpenAI(
            azure_ad_token_provider=token_provider,
            api_version="2023-05-15",
            azure_endpoint=endpoint
        )
        return self._client

    def synthesize(self, prompt: str, search_results: List[SearchResult]) -> str:
        """
        Generates a grounded completion based on user query and retrieval results.
        """
        logging.info("   [Completion] Synthesizing final response...")
        
        try:
            client = self._get_client()
            
            # Construct the context block
            context = ""
            for i, result in enumerate(search_results):
                context += f"\n--- EVIDENCE {i+1} ---\n"
                context += f"SOURCE: {result.title} (by {result.author})\n"
                context += f"CONTENT: {result.content}\n"

            system_prompt = """
            You are a highly capable AI assistant helping a user with a specific query. 
            
            YOUR SOURCE MATERIAL:
            1. SEARCH RESULTS: These are extracts from private documentation (provided in the prompt).
            2. INTERNAL KNOWLEDGE: You have access to high-value, timely, and coherent parametric knowledge 
               upon which you were trained.
               
            REPSONSE GUIDELINES:
            - Blend the SEARCH RESULTS with your INTERNAL KNOWLEDGE to provide a comprehensive answer.
            - If the search results provide specific data, prioritize that data for accuracy.
            - Use your internal knowledge to provide broader context, coherence, and professional depth.
            - Use Markdown formatting for clarity (bolding, lists, headers).
            - Cite your sources from the SEARCH RESULTS using [Source Name] if applicable.
            """

            user_message = f"""
            USER QUERY: {prompt}
            
            RETRIEVED EVIDENCE:
            {context}
            
            Based on the evidence above and your internal high-value knowledge, 
            please provide a detailed and professional completion.
            """

            response = client.chat.completions.create(
                model=self._settings.reflection_deployment,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                temperature=0.3 # Balanced between factual and creative
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            logging.error(f"Completion Agent failed: {e}")
            return f"I encountered an error during synthesis: {str(e)}"
