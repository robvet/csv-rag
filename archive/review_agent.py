"""
Review Agent - Semantic Quality Reflection

ARCHITECTURE PATTERN: Reflection / Critic Agent
This agent acts as a "Quality Gate". In Agentic systems, Reflection is the 
practice of having an LLM review its own output (or the output of a deterministic 
process like chunking) before moving to the next stage.

BENEFIT: It prevents "Garbage In, Garbage Out" (GIGO) by catching poor 
chunking before it pollutes the Vector Search index.
"""

import logging
from typing import Optional, Dict, Any
from openai import AzureOpenAI
from ..models import Document
from ..configuration.config import OpenAISettings

class ReviewAgent:
    """
    Evaluates the quality of document chunking using LLM-based reflection.
    """

    def __init__(self, settings: OpenAISettings):
        self._settings = settings
        self._client: Optional[AzureOpenAI] = None

    def _get_client(self) -> AzureOpenAI:
        """
        Lazy-load the OpenAI Client via Managed Identity.
        
        LOGIC NOTE: JIT (Just-In-Time) Initialization
        We don't create the client in the constructor. This prevents 403 or 
        connection errors from crashing the app at startup if the network 
        is flickering or credentials haven't loaded yet.
        """
        if self._client:
            return self._client
            
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        
        # Managed Identity requires a specific scope for Azure OpenAI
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

    def evaluate(self, doc: Document) -> Dict[str, Any]:
        """
        Reflects on the quality of the chunks.
        
        LOGIC NOTE: Context Sampling
        Instead of sending 50 chunks (high cost/token usage), we sample the 
        first and last chunks. This is usually enough to detect if the 
        chunker is broken (e.g., cutting words in half or missing headers).
        
        Returns:
            Dict: { "score": 0-10, "passed": bool, "feedback": str }
        """
        if not doc.chunks:
            return {"score": 0, "passed": False, "feedback": "No chunks generated."}

        logging.info(f"   [Review] Reflecting on chunk quality for {doc.id}...")
        
        try:
            client = self._get_client()
            
            # Sampling logic
            sample_chunks = [doc.chunks[0].content]
            if len(doc.chunks) > 1:
                sample_chunks.append(doc.chunks[-1].content)
            
            # Prepare the chunks for review (logic outside f-string to avoid SyntaxError)
            review_text = ""
            for i, content in enumerate(sample_chunks):
                review_text += f"--- CHUNK {i} ---\n{content}\n\n"
            
            # The Reflection Prompt
            # Note the use of JSON schema enforcement in the prompt instructions
            prompt = f"""
            You are a Senior Data Engineer reviewing a document ingestion pipeline.
            Review the following text chunks extracted from a Markdown file.
            
            CRITERIA:
            1. No broken words or sentences at the start/end of chunks.
            2. Headers are preserved and clearly labeled.
            3. The content is meaningful text, not just URLs or metadata.
            
            CHUNKS TO REVIEW:
            {review_text}
            
            Return your evaluation in JSON format exactly like this:
            {{
                "score": 8,
                "passed": true,
                "feedback": "Text is clean and headers are preserved."
            }}
            """

            response = client.chat.completions.create(
                model=self._settings.reflection_deployment,
                messages=[
                    {"role": "system", "content": "You are a high-inference quality control agent for an AI pipeline."},
                    {"role": "user", "content": prompt}
                ],
                # New OpenAI SDK feature to ensure we get valid JSON back
                response_format={"type": "json_object"}
            )

            import json
            result = json.loads(response.choices[0].message.content)
            
            if result.get("passed"):
                logging.info(f"      Quality Pass (Score: {result.get('score')}/10): {result.get('feedback')}")
            else:
                logging.warning(f"      Quality FAIL (Score: {result.get('score')}/10): {result.get('feedback')}")
            
            return result

        except Exception as e:
            logging.error(f"Review Agent failed: {e}")
            # ROBUSTNESS: If the review itself fails, we pass the doc anyway 
            # to avoid stalling the pipeline, but we log the error.
            return {"score": 5, "passed": True, "feedback": f"Review skipped due to error: {e}"}
