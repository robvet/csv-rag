"""
Ingestion Pipeline - Main Entry Point

ARCHITECTURE PATTERN: Entry Point / Orchestrator
Similar to a C# Program.cs, this file is responsible for bootstrapping the 
application context, loading configuration, and initiating the primary workflow.
"""

import sys
import os
import logging
import subprocess
from pathlib import Path
from fastapi import FastAPI
import uvicorn

# Add project root to path for absolute imports (ensures 'src.' works regardless of execution dir)
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration.config import get_settings
from src.api.routes import router as api_router
from src.agents.ingest_agent import IngestAgent
from src.orchestrator.csv_orchestrator import CsvOrchestrator
from src.agents.csv_agent import CsvParsingAgent
from src.agents.embedding_agent import EmbeddingAgent
from src.agents.indexing_agent import IndexingAgent
from src.agents.tagging_agent import TaggingAgent

# Initialize FastAPI App
app = FastAPI(
    title="AgenticIQ API",
    description="REST API for Document Ingestion and Search",
    version="1.0.0"
)

# Register the routes (similar to app.MapControllers() in ASP.NET)
app.include_router(api_router)

@app.on_event("startup")
async def startup_event():
    """
    BACKGROUND TASK: Scan Azure Storage for CSV files on startup.
    This mimics the original behavior of automatically processing files 
    found in the 'ingest' container folder.
    """
    # Ensure logging is set up before we try to log anything in startup
    settings = get_settings()
    
    try:
        logging.info("--- Starting Background CSV Scan ---")
        ingest_agent = IngestAgent(settings.azure_storage)
        
        # 1. Scan the container for CSV files (empty prefix to scan root)
        csv_files = ingest_agent.list_documents("", extension=".csv")
        
        if not csv_files:
            logging.info("--- Startup Scan: No CSV files found in the container. ---")
            return
            
        logging.info(f"--- Startup Scan: Found {len(csv_files)} CSV files to process. ---")
        
        # 2. Initialize Agents
        # By passing None, the CsvParsingAgent will automatically use all columns
        parser = CsvParsingAgent(embed_columns=None, extract_columns=None) 
        embedder = EmbeddingAgent(settings.openai)
        indexer = IndexingAgent(settings.azure_search)
        tagger = TaggingAgent(settings.openai)
        
        orchestrator = CsvOrchestrator(parser, embedder, indexer, tagger)
        
        # 3. Process each file
        for file_path in csv_files:
            logging.info(f"Processing {file_path}...")
            try:
                # Download raw CSV content
                csv_content = ingest_agent.load_raw(file_path)
                
                # Run Pipeline
                total_indexed = await orchestrator.run(csv_content)
                logging.info(f"Successfully indexed {total_indexed} records from {file_path}")
                
                # Move to processed folder
                ingest_agent.move_to_processed(file_path)
                
            except Exception as e:
                logging.error(f"Failed to process {file_path}: {e}")
                ingest_agent.move_to_failed(file_path, str(e))
                
    except Exception as e:
        logging.error(f"Startup CSV scan failed: {e}")

def setup_diagnostics(debug_mode: bool = False):
    """
    OBSERVABILITY PATTERN: Standardized Logging
    Configures a dual-output logger:
    - pipeline.log: Captures DEBUG level (raw SDK wire traffic) for troubleshooting.
    - Console: Dynamic level based on .env 'DEBUG' setting.
    """
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        filename=os.path.join(Path(__file__).parent.parent, 'pipeline.log'),
        filemode='a'
    )
    # Ensure the root logger doesn't double-log to console if we add a handler
    root_logger = logging.getLogger('')
    root_logger.handlers = []
    root_logger.setLevel(logging.DEBUG)
    
    console = logging.StreamHandler(sys.stdout)
    
    # LOGIC: Dynamic Console Verbosity
    # If DEBUG=True in .env, we show everything (including Pydantic checks).
    # If False, we keep the console clean for the end user.
    console.setLevel(logging.DEBUG if debug_mode else logging.INFO)
    
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    console.setFormatter(formatter)
    logging.getLogger('').addHandler(console)

def kill_process_on_port(port: int):
    """Finds and kills any process listening on the specified port (Windows)."""
    try:
        result = subprocess.run(['netstat', '-ano'], capture_output=True, text=True)
        for line in result.stdout.splitlines():
            if f":{port}" in line and 'LISTENING' in line:
                parts = line.strip().split()
                if len(parts) >= 5:
                    pid = parts[-1]
                    print(f"WARNING: Port {port} is in use by PID {pid}. Auto-killing it...")
                    subprocess.run(['taskkill', '/F', '/PID', pid], capture_output=True)
                    return
    except Exception as e:
        print(f"Failed to kill process on port {port}: {e}")

def main() -> int:
    """Main entry point: Load settings and start the FastAPI server."""
    try:
        # 1. Load Settings (PYDANTIC PATTERN: Fail-Fast Validation)
        settings = get_settings() # from config.py

        setup_diagnostics(settings.debug)
        
        logging.info("--- API Server Initializing ---")
        
        # 2. Global Azure Identity Setup
        if settings.azure_tenant_id:
            os.environ["AZURE_TENANT_ID"] = settings.azure_tenant_id
            
        # 3. Start Uvicorn Server
        # This replaces the old sequential pipeline run with a long-running web server
        kill_process_on_port(8000)
        uvicorn.run(
            "src.main:app", 
            host="0.0.0.0", 
            port=8000, 
            reload=False
        )
        
        return 0
        
    except Exception as e:
        print(f"FATAL BOOTSTRAP ERROR: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())
