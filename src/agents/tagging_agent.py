"""
Tagging Agent - Semantic Categorization (SLM)

ARCHITECTURE PATTERN: Side-Effect Processor / Enrichment Agent
This agent uses a Small Language Model (SLM) to categorize and tag documents. 
By using an SLM instead of a Frontier model, we achieve high throughput and 
low cost for a relatively simple task.

DESIGN PATTERN: Task-Specific Brain Mapping
In a "Logic-First" architecture, we point specific tasks at the most 
cost-effective model that can handle them. Tagging is a perfect candidate 
for models like GPT-4o-mini or Phi-3.
"""

import logging
import json
from typing import Optional, List
from openai import AzureOpenAI
from ..models import Document
from ..configuration.config import OpenAISettings

class TaggingAgent:
    """
    Extracts semantic keywords and tags from a document using an SLM.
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

    async def extract_entities(self, text: str) -> List[str]:
        """
        Uses an SLM to extract entities (People, Organizations, Locations) from a text string.
        """
        if not text:
            return []

        logging.info(f"   [Tagging] Extracting entities from text (using SLM)...")
        
        try:
            client = self._get_client()
            
            prompt = f"""
            You are an entity extraction service. 
            Review the following text and extract key entities such as People, Organizations, Locations, or important Keywords.
            
            TEXT:
            {text}
            
            Return ONLY a JSON object like this:
            {{
                "entities": ["Entity1", "Entity2", "Entity3"]
            }}
            """

            # Note: In a fully async pipeline, you would use AsyncAzureOpenAI.
            # For simplicity here, we are wrapping the sync call.
            response = client.chat.completions.create(
                model=self._settings.tagging_deployment,
                messages=[
                    {"role": "system", "content": "You are a specialized entity extraction assistant."},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"}
            )

            result = json.loads(response.choices[0].message.content)
            entities = result.get("entities", [])
            
            logging.debug(f"      SLM extracted {len(entities)} entities: {entities}")
            return entities

        except Exception as e:
            logging.error(f"Entity Extraction failed: {e}")
            return []

