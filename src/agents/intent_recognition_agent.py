"""
Intent Recognition Agent - Prompt Cleansing & Query Refinement

ARCHITECTURE PATTERN: Input Pre-processor
This agent takes a raw, potentially noisy user prompt and transforms it into 
a clinical "Search Intent". It removes filler words, expands abbreviations, 
and focuses on the core Request.

BENEFIT: Significantly improves retrieval accuracy in the Vector Index by 
matching the "Meaning" instead of the "Noise".
"""

import logging
from typing import Optional
from openai import AzureOpenAI
from ..configuration.config import OpenAISettings

class IntentRecognitionAgent:
    """
    Cleanses and refines user prompts using an SLM for cost-efficiency.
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

        self._client = AzureOpenAI(
            azure_ad_token_provider=token_provider,
            api_version="2023-05-15",
            azure_endpoint=self._settings.azure_endpoint
        )
        return self._client

    def refine(self, raw_prompt: str) -> str:
        """
        Refines a raw string into a search-optimized intent string.
        """
        logging.info("   [Intent] Refining user prompt for search...")
        
        try:
            client = self._get_client()
            
            prompt = f"""
            You are an Intent Recognition Agent. Your job is to take a raw user prompt 
            and rephrase it to be optimized for a Semantic Search query.
            
            GOALS:
            1. Remove conversational filler (e.g., "Can you tell me about...", "I was wondering if...")
            2. Expand technical abbreviations if contextually obvious.
            3. Normalize the casing and focus on the core nouns and verbs.
            
            RAW USER PROMPT:
            "{raw_prompt}"
            
            Return ONLY the refined search string. No preamble, no explanation.
            """

            response = client.chat.completions.create(
                model=self._settings.tagging_deployment,
                messages=[
                    {"role": "system", "content": "You are a specialized search intent optimizer."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0 # Keep it clinical and consistent
            )

            refined_intent = response.choices[0].message.content.strip()
            # Remove any wrapping quotes if the model added them
            refined_intent = refined_intent.strip('"')
            
            logging.debug(f"      Original: {raw_prompt}")
            logging.debug(f"      Refined: {refined_intent}")
            return refined_intent

        except Exception as e:
            logging.error(f"Intent Recognition Agent failed: {e}")
            # Fallback: Return original prompt if AI synthesis fails
            return raw_prompt
