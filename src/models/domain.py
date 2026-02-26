"""
Data Models - Pipeline State & Document Schema

ARCHITECTURE PATTERN: Anemic Domain Model / Data Transfer Objects (DTO)
This file defines the 'shape' of our data. In Agentic architectures, it is 
best practice to keep logic in specialized Agents and data in these simple 
models. This ensures a clean "Separation of Concerns" (SoC).

BENEFIT: Makes the system extremely easy to debug (you can inspect a 'Document' 
object at any stage) and simple to unit test.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict, Any

@dataclass
class ImageRef:
    """
    Reference to an image asset discovered within a document.
    
    LOGIC NOTE: Resource Promotion
    This model bridges the gap between a local markdown link (original_path) 
    and its eventual permanent home in Azure Blob Storage (storage_url).
    """
    original_path: str
    alt_text: Optional[str] = None
    storage_url: Optional[str] = None
    position: int = 0

@dataclass
class Chunk:
    """
    A semantic, searchable unit of text.
    
    LOGIC NOTE: The 'Atom' of Search
    This is the core unit indexed in Azure AI Search. It contains the 
    original text content, the heading context (to preserve topic), 
    and the numerical 'embedding' vector used for Semantic Retrieval.
    """
    id: str
    document_id: str
    content: str
    heading: str
    index: int
    total: int
    embedding: Optional[List[float]] = None
    previous_chunk_id: Optional[str] = None
    next_chunk_id: Optional[str] = None
    content_length: int = 0

@dataclass
class Document:
    """
    The primary entity flowing through the pipeline.
    
    ARCHITECTURE: The 'Living Document'
    As each agent (Ingest -> Parse -> Image -> Chunker -> Embedder) touches 
    this object, it enriches it with more data. By the time it hits the 
    IndexingAgent, it is a "fully saturated" knowledge object ready for storage.
    """
    id: str
    source_path: str
    raw_content: str
    clean_content: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    images: List[ImageRef] = field(default_factory=list)
    chunks: List[Chunk] = field(default_factory=list)

@dataclass
class StepTrace:
    """
    OBSERVABILITY PATTERN: Standardized Trace
    Captures high-resolution timing and status for a single agent's execution.
    This allows us to answer: "Which step took the longest?" and "Exactly 
    where did the document fail?"
    """
    name: str
    start_time: datetime = field(default_factory=datetime.utcnow)
    end_time: Optional[datetime] = None
    duration_ms: float = 0
    status: str = "running"
    error: Optional[str] = None

    def complete(self, status: str = "success", error: Optional[str] = None):
        """Calculates total duration and 'seals' the trace for the log."""
        self.end_time = datetime.utcnow()
        self.duration_ms = (self.end_time - self.start_time).total_seconds() * 1000
        self.status = status
        self.error = error

@dataclass
class PipelineRun:
    """
    The 'Memory' of a single document's journey.
    
    ARCHITECTURE: Unit of Work
    This object lives for the duration of a single run. It acts as the 
    container for both the data (Document) and the operational telemetry 
    (Traces) of the entire sequential workflow.
    """
    document_path: str
    run_id: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S"))
    traces: List[StepTrace] = field(default_factory=list)
    document: Optional[Document] = None
    status: str = "running"
    
    def start_step(self, name: str) -> StepTrace:
        """Helper to create and register a new trace in one call."""
        trace = StepTrace(name=name)
        self.traces.append(trace)
        return trace
@dataclass
class SearchResult:
    """
    Represents a single piece of evidence found in Azure AI Search.
    """
    id: str
    content: str
    score: float
    title: str
    author: str
    heading: Optional[str] = None
    source_url: Optional[str] = None
    
@dataclass
class QueryRun:
    """
    The 'Memory' of a single RAG query.
    """
    original_prompt: str
    run_id: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d%H%M%S"))
    intent: Optional[str] = None
    search_results: List[SearchResult] = field(default_factory=list)
    completion: Optional[str] = None
    traces: List[StepTrace] = field(default_factory=list)
    status: str = "running"

    def start_step(self, name: str) -> StepTrace:
        """Helper to create and register a new trace in one call."""
        trace = StepTrace(name=name)
        self.traces.append(trace)
        return trace
