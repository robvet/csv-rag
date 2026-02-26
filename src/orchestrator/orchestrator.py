"""
Orchestration Agent - Sequential Workflow Controller

ARCHITECTURE PATTERN: Chain of Responsibility / State Machine
This agent manages the lifecycle of a single document. It acts as the "Brain" 
of the pipeline, coordinating several specialized agents (Ingest, Parse, 
Image, Chunk, Review, Embed, Index).

BENEFIT: Each agent is decoupled. The Orchestrator only knows "What" to do 
next, while the agents know "How" to do it.
"""

import logging
from src.models import PipelineRun, Document
from src.agents.ingest_agent import IngestAgent
from src.agents.embedding_agent import EmbeddingAgent
from src.agents.indexing_agent import IndexingAgent
from src.agents.tagging_agent import TaggingAgent

class OrchestrationAgent:
    """
    Coordinates the pipeline and handles the final outcome of the document.
    """
    
    def __init__(self, settings):
        """
        Initialize the orchestrator with the global settings object.
        """
        self._settings = settings

    @property
    def ingest(self):
        """
        Lazy-load property for document discovery.
        
        LOGIC NOTE: This property allows main.py to access the IngestAgent's 
        listing capabilities without the Orchestrator having to instantiate 
        it manually every time.
        """
        return IngestAgent(self._settings.azure_storage)

    def run(self, document_path: str) -> PipelineRun:
        """
        Runs the sequential pipeline for a single document.
        
        LOGIC NOTE: The 'PipelineRun' object
        We pass this object through every step. It acts as the "Memory" of the 
        execution, recording timing, errors, and the final state.
        """
        run = PipelineRun(document_path=document_path)
        logging.info(f"--- Starting Pipeline for: {document_path} ---")
        
        # We instantiate a local ingest_agent to handle both loading and the 
        # final movement of the file (Success/Failure) at the end.
        ingest_agent = IngestAgent(self._settings.azure_storage)
        
        try:
            # 1. INGESTION STAGE: Retrieval from Cloud
            t = run.start_step("Ingest")
            run.document = ingest_agent.load(document_path)
            t.complete()

            # 2. PARSING STAGE: Structural Extraction
            # t = run.start_step("Parse")
            # ParsingAgent().parse(run.document)
            # t.complete()

            # 3. IMAGE STAGE: Asset Migration & Relinking
            # t = run.start_step("Images")
            # ImageAgent(self._settings.azure_storage).process(run.document)
            # t.complete()

            # 4. CHUNKING STAGE: Semantic Partitioning
            # t = run.start_step("Chunk")
            # ChunkerAgent(self._settings.chunking).chunk(run.document)
            # t.complete()

            # 5. REFLECTION STAGE: LLM-based Quality Gate
            #
            # LOGIC NOTE: Branching Logic
            # If the ReviewAgent determines the quality is poor, we 'fail-fast' 
            # and move to the 'except' block, preventing bad data from 
            # ever hitting the Vector Index.
            # t = run.start_step("Review")
            # review_result = ReviewAgent(self._settings.openai).evaluate(run.document)
            # t.complete()
            
            # if not review_result.get("passed"):
            #     raise Exception(f"Quality Review Failed: {review_result.get('feedback')}")
            
            # 6. TAGGING STAGE: Semantic Categorization (SLM)
            #
            # LOGIC NOTE: Tiered Intelligence (SLM)
            # We use a specialized, lower-cost model for the structured task of 
            # tagging. This keeps the pipeline economical while maintaining quality.
            t = run.start_step("Tagging")
            ai_tags = TaggingAgent(self._settings.openai).extract_tags(run.document)
            t.complete()

            if ai_tags:
                existing_tags = run.document.metadata.get('tags', [])
                # Merge manual and AI tags without duplicates
                combined_tags = list(set(existing_tags + ai_tags))
                run.document.metadata['tags'] = combined_tags

            # 7. EMBEDDING STAGE: Vector Transformation (LLM)
            t = run.start_step("Embed")
            EmbeddingAgent(self._settings.openai).embed(run.document)
            t.complete()

            # 8. INDEXING STAGE: Sync to AI Search Sink
            t = run.start_step("Index")
            IndexingAgent(self._settings.azure_search).index(run.document)
            t.complete()

            # FINAL OUTCOME: Success
            # We move the file to the 'processed' folder to signify completion.
            run.status = "completed"
            ingest_agent.move_to_processed(document_path)
            logging.info(f"--- SUCCESS: {document_path} ---")

        except Exception as e:
            # FINAL OUTCOME: Failure
            # We transition the state to 'failed' and move the physical file 
            # to the 'failed' folder so an operator can investigate.
            run.status = "failed"
            
            # If a step was currently 'running' when the crash happened, mark it failed.
            if run.traces and run.traces[-1].status == "running":
                run.traces[-1].complete(status="failed", error=str(e))
            
            # Physical movement in Azure Storage
            ingest_agent.move_to_failed(document_path, reason=str(e))
            logging.error(f"!!! PIPELINE FAILURE: {document_path} | Error: {e}")
            
        return run
