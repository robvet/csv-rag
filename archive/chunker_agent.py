"""
Chunker Agent - Semantic Document Partitioning

ARCHITECTURE PATTERN: Structural Splitting / Context Preservation
This agent decomposes a document into smaller 'atoms' (Chunks) that fit 
within the token limits of LLMs (Azure OpenAI). 

DESIGN PATTERN: Header-First Chunking
By splitting at headers (H1-H6), we ensure that each chunk represents 
a single 'topic.' This significantly improves retrieval quality because 
the vector embedding captures a coherent concept rather than random snippets.
"""

import re
import logging
from ..models import Document, Chunk
from ..configuration.config import ChunkingSettings

class ChunkerAgent:
    """
    Decomposes a document into smaller, searchable units based on Markdown headers.
    """
    
    def __init__(self, settings: ChunkingSettings):
        """
        Initialize the chunker with size constraints from Pydantic settings.
        """
        self._max_size = settings.max_chunk_size

    def chunk(self, doc: Document):
        """
        Executes the splitting logic on the document's cleaned content.
        
        LOGIC NOTE: The 'Intro' Chunk
        Many documents have text BEFORE the first header. This agent explicitly 
        captures that 'Intro' section to ensure no content is lost during the split.
        
        LOGIC NOTE: Structural Regex (H1-H6)
        We use a regex that identifies lines starting with 1 to 6 '#' symbols.
        The capturing group '(^#{1,6}\s*.*$)' is critical: it tells 're.split' 
        to INCLUDE the delimiter (the header text) in the resulting list.
        """
        logging.info(f"   [Chunk] Partitioning {doc.id} (Max: {self._max_size} chars)")
        try:
            # Prefer 'clean_content' from the ParsingAgent (which has images/FM handled)
            text = doc.clean_content or doc.raw_content
            
            # 1. Structural Split: creates a list [intro, header1, body1, header2, body2...]
            parts = re.split(r'(^#{1,6}\s*.*$)', text, flags=re.MULTILINE)
            
            # EDGE CASE: Document has no headers. We provide a default 'General' header.
            if len(parts) == 1:
                logging.debug("      No headers found. Treating as a single chunk.")
                parts = ["", "General", text]

            chunks = []
            
            # 2. Extract Intro: The part BEFORE the first header (index 0)
            if parts[0].strip():
                self._add_to_list(doc, chunks, "Intro", parts[0].strip())

            # 3. Process Header/Body Pairs
            # Since we step by 2, 'i' is the Header and 'i+1' is the Body text.
            for i in range(1, len(parts), 2):
                header = parts[i].strip()
                content = parts[i+1].strip() if i+1 < len(parts) else ""
                
                # We combine header and body so the Vector embedding 'sees' the context.
                full_chunk_text = f"{header}\n\n{content}"
                self._add_to_list(doc, chunks, header, full_chunk_text)

            # Post-Processing: Link the chunks and update totals
            total_chunks = len(chunks)
            for i, c in enumerate(chunks):
                c.total = total_chunks
                
                # LOGIC NOTE: Linked List (RAG Context Expansion)
                # By storing the IDs of the neighbors, the UI can easily pull 
                # 'more context' for a search result without doing more vector math.
                if i > 0:
                    c.previous_chunk_id = chunks[i-1].id
                if i < total_chunks - 1:
                    c.next_chunk_id = chunks[i+1].id
                
            doc.chunks = chunks
            logging.info(f"      Created {total_chunks} chunks.")
            
        except Exception as e:
            logging.error(f"Critical failure in ChunkerAgent: {e}")
            raise Exception(f"Chunker Agent failed: {str(e)}")

    def _add_to_list(self, doc, chunk_list, header, text):
        """
        Safeguard logic to ensure no chunk exceeds the hard character limit.
        
        LOGIC NOTE: Smart Slicing (Sentence-Aware)
        If a section is too large, we don't just 'hack' it at 1000 characters. 
        We look backwards from the limit for a natural breaking point:
        1. A newline (\n) - Best for structure.
        2. A period + space (. ) - Best for semantic meaning.
        
        This prevents cutting a sentence like "The user is not... [NEXT CHUNK] ...authorized."
        """
        if len(text) <= self._max_size:
            chunk_list.append(self._build(doc, text, header, len(chunk_list)))
        else:
            # Recursive/Iterative split for oversized sections
            logging.debug(f"      Section '{header}' exceeds limit ({len(text)}). Applying Smart Slicing.")
            
            start = 0
            while start < len(text):
                # Take a 'bite' of the text up to the max size
                end = start + self._max_size
                
                if end >= len(text):
                    # Final slice of the section
                    slice_text = text[start:]
                    slice_header = f"{header} (cont)" if start > 0 else header
                    chunk_list.append(self._build(doc, slice_text, slice_header, len(chunk_list)))
                    break
                
                # Lookback Zone: We look back to find a break point
                lookback_zone = text[start:end]
                break_point = -1
                
                # PRIORITY 1: Newline (Paragraph break)
                break_point = lookback_zone.rfind('\n')
                
                # PRIORITY 2: Sentence End
                if break_point == -1:
                    break_point = lookback_zone.rfind('. ')
                
                # SAFETY: If no break point found in the last 50% of the chunk, 
                # we just use the hard limit to avoid tiny chunks.
                if break_point == -1 or break_point < (self._max_size * 0.5):
                    actual_end = end
                else:
                    actual_end = start + break_point + 1
                
                slice_text = text[start:actual_end].strip()
                slice_header = f"{header} (cont)" if start > 0 else header
                
                if slice_text:
                    chunk_list.append(self._build(doc, slice_text, slice_header, len(chunk_list)))
                
                start = actual_end

    def _build(self, doc, text, header, index) -> Chunk:
        """
        Factory method for creating consistent Chunk models.
        """
        return Chunk(
            id=f"{doc.id}-c{index}",
            document_id=doc.id,
            content=text,
            heading=header,
            index=index,
            total=0,
            content_length=len(text)
        )
