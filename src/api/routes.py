from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging
import os
import shutil
from pathlib import Path

from src.configuration.config import get_settings
from src.orchestrator.csv_orchestrator import CsvOrchestrator
from src.agents.csv_agent import CsvParsingAgent
from src.agents.embedding_agent import EmbeddingAgent
from src.agents.indexing_agent import IndexingAgent
from src.agents.tagging_agent import TaggingAgent

# Create a router instance (similar to a Controller in ASP.NET)
router = APIRouter(
    prefix="/api/v1",
    tags=["ingestion"]
)

# --- Models for Request/Response ---
class IngestionRequest(BaseModel):
    filename: str
    content: str

class CsvIngestionRequest(BaseModel):
    content: str
    embed_columns: List[str]
    extract_columns: List[str]

class IngestionResponse(BaseModel):
    status: str
    message: str
    document_id: Optional[str] = None

class CsvIngestionResponse(BaseModel):
    status: str
    message: str
    records_indexed: int

class SearchRequest(BaseModel):
    query: str
    top_n: int = 5

class LocalIngestionResponse(BaseModel):
    status: str
    files_processed: int
    files_failed: int
    total_records_indexed: int
    details: List[str]

# --- Endpoints ---

@router.post("/ingest/csv", response_model=CsvIngestionResponse)
async def ingest_csv(request: CsvIngestionRequest):
    """
    Endpoint to process a CSV file row by row.
    """
    try:
        settings = get_settings()
        
        # Initialize Agents
        parser = CsvParsingAgent(request.embed_columns, request.extract_columns)
        embedder = EmbeddingAgent(settings.openai)
        indexer = IndexingAgent(settings.azure_search)
        tagger = TaggingAgent(settings.openai)
        
        # Initialize Orchestrator
        orchestrator = CsvOrchestrator(parser, embedder, indexer, tagger)
        
        # Run Pipeline
        total_indexed = await orchestrator.run(request.content)
        
        return CsvIngestionResponse(
            status="success", 
            message="Successfully ingested CSV",
            records_indexed=total_indexed
        )
            
    except Exception as e:
        logging.error(f"CSV Ingestion error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/ingest", response_model=IngestionResponse)
async def ingest_document(request: IngestionRequest):
    """
    Endpoint to upload and process a document through the ingestion pipeline.
    """
    try:
        settings = get_settings()
        # orchestrator = OrchestrationAgent(settings)
        
        # # 1. Upload to 'ingest' folder via IngestAgent
        # source_path = orchestrator.ingest.upload(request.filename, request.content.encode('utf-8'))
        
        # # 2. Run Pipeline
        # run_results = orchestrator.run(source_path)
        
        # if run_results.status == "completed":
        #     return IngestionResponse(
        #         status="success", 
        #         message=f"Successfully ingested {request.filename}",
        #         document_id=source_path
        #     )
        # else:
        #     raise HTTPException(status_code=500, detail=f"Pipeline failed for {request.filename}")
        return IngestionResponse(
            status="success", 
            message=f"Successfully ingested {request.filename}",
            document_id="placeholder"
        )
            
    except Exception as e:
        logging.error(f"Ingestion error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/search")
async def search_documents(request: SearchRequest):
    """
    Endpoint to search the knowledge base.
    Note: Requires initializing the Search/Embedding agents.
    """
    # Placeholder for search logic (would wire up to SearchAgent/EmbeddingAgent)
    return {"message": "Search endpoint placeholder", "query": request.query}

@router.post("/ingest/local", response_model=LocalIngestionResponse)
async def ingest_local_csv():
    """
    Scans the local ingest folder for CSV files, processes each one 
    through the pipeline, and moves them to processed/ or failed/.
    
    Trigger: curl -X POST http://localhost:8000/api/v1/ingest/local
    """
    settings = get_settings()
    local = settings.local_ingest

    if not local.enabled:
        raise HTTPException(status_code=403, detail="Local ingestion is disabled. Set LOCAL_INGEST_ENABLED=true in .env")

    ingest_dir = Path(local.ingest_path)
    processed_dir = Path(local.processed_path)
    failed_dir = Path(local.failed_path)

    if not ingest_dir.exists():
        raise HTTPException(status_code=404, detail=f"Ingest folder not found: {ingest_dir.resolve()}")

    # Ensure output folders exist
    processed_dir.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)

    csv_files = list(ingest_dir.glob("*.csv"))
    if not csv_files:
        return LocalIngestionResponse(
            status="success", files_processed=0, files_failed=0,
            total_records_indexed=0, details=["No CSV files found in ingest folder."]
        )

    # Initialize agents once for all files
    parser = CsvParsingAgent(embed_columns=None, extract_columns=None)
    embedder = EmbeddingAgent(settings.openai)
    indexer = IndexingAgent(settings.azure_search)
    tagger = TaggingAgent(settings.openai)
    orchestrator = CsvOrchestrator(parser, embedder, indexer, tagger)

    files_ok = 0
    files_fail = 0
    total_indexed = 0
    details = []

    for csv_file in csv_files:
        try:
            csv_content = csv_file.read_text(encoding="utf-8")
            count = await orchestrator.run(csv_content)
            total_indexed += count
            files_ok += 1
            shutil.move(str(csv_file), str(processed_dir / csv_file.name))
            details.append(f"OK: {csv_file.name} ({count} records)")
            logging.info(f"[Local Ingest] {csv_file.name} -> processed ({count} records)")
        except Exception as e:
            files_fail += 1
            shutil.move(str(csv_file), str(failed_dir / csv_file.name))
            details.append(f"FAIL: {csv_file.name} ({str(e)})")
            logging.error(f"[Local Ingest] {csv_file.name} -> failed: {e}")

    return LocalIngestionResponse(
        status="success" if files_fail == 0 else "partial",
        files_processed=files_ok,
        files_failed=files_fail,
        total_records_indexed=total_indexed,
        details=details
    )

@router.get("/health")
async def health_check():
    """Simple health check endpoint."""
    return {"status": "healthy"}
