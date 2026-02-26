"""
Pipeline Agents.

Each agent is responsible for a specific step in the ingestion process.
They operate on the Document model and perform their specific task.

NOTE: The following agents were archived (moved to /archive):
  - ParsingAgent (parsing_agent.py)
  - ChunkerAgent (chunker_agent.py)
  - ImageAgent (image_agent.py)
  - ReviewAgent (review_agent.py)
"""

from .ingest_agent import IngestAgent
from .embedding_agent import EmbeddingAgent
from .indexing_agent import IndexingAgent
from .tagging_agent import TaggingAgent
from .intent_recognition_agent import IntentRecognitionAgent
from .search_agent import SearchAgent
from .completion_agent import CompletionAgent

__all__ = [
    "IngestAgent",
    "EmbeddingAgent",
    "IndexingAgent",
    "TaggingAgent",
    "IntentRecognitionAgent",
    "SearchAgent",
    "CompletionAgent"
]
