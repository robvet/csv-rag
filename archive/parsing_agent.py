"""
Parsing Agent - Markdown Content Deconstruction

ARCHITECTURE PATTERN: Pipeline Processor / Transformation Agent
This agent focuses on structural analysis. It decomposes raw text into 
structured components (Front Matter, Images, Clean Text) without modifying 
the original source.

DESIGN PATTERN: Strategy Pattern (Regex-based)
Instead of using heavy markdown-to-html libraries (which are often slow and 
over-engineered), this agent uses lightweight Regular Expressions to target 
specific elements. This gives us "surgical precision" over extraction.
"""

import re
import yaml
import logging
from ..models import Document, ImageRef

class ParsingAgent:
    """
    Orchestrates the extraction of metadata and structural references from Markdown.
    """

    def parse(self, doc: Document):
        """
        Processes a document in-place to extract its internal structure.
        
        LOGIC NOTE: In-Place Modification
        In Python, objects like 'Document' are passed by reference. This agent 
        mutates the object directly, enriching it with images and metadata.
        """
        logging.info(f"   [Parse] Deconstructing structure for: {doc.id}")
        try:
            content = doc.raw_content

            # 1. Front Matter Extraction (STRICTER LOGIC)
            # 
            # LOGIC NOTE: Non-Greedy Matching (.*?)
            # We use '^---\s*\n(.*?)\n---\s*?\n' to capture everything between 
            # the first two '---' markers. 
            # re.DOTALL is critical: it allows the '.' to match newline characters, 
            # which is necessary since front matter spans multiple lines.
            fm_match = re.match(r'^---\s*\n(.*?)\n---\s*?\n', content, re.DOTALL)
            
            if fm_match:
                try:
                    # We use PyYAML to turn the string block into a Python dictionary.
                    fm_data = yaml.safe_load(fm_match.group(1)) or {}
                    
                    # We take everything AFTER the match to be our 'Clean' content.
                    clean_text = content[fm_match.end():].strip()
                    
                    # Store extracted metadata for use in the Search Index later.
                    doc.metadata['title'] = fm_data.get('title')
                    doc.metadata['author'] = fm_data.get('author')
                    doc.metadata['tags'] = fm_data.get('tags', [])
                    doc.metadata['date'] = fm_data.get('date')  # Added for pruning logic
                    doc.metadata['front_matter'] = fm_data
                except yaml.YAMLError as ye:
                    logging.warning(f"Malformed front matter in {doc.source_path}: {ye}")
                    clean_text = content.strip()
            else:
                # No front matter found, treat the whole file as clean text.
                clean_text = content.strip()

            # 1.5 Title Discovery (Logic-First Fallback)
            # If no title was found in the YAML front matter, we scan the body for the 
            # first # H1 header. This ensures the Search Index has a meaningful name 
            # for the document even if the author skipped the metadata block.
            if not doc.metadata.get('title'):
                # Regex logic: Start of line (^), '#' symbol, space, then capture everything else.
                h1_match = re.search(r'^#\s+(.+)$', clean_text, re.MULTILINE)
                if h1_match:
                    doc.metadata['title'] = h1_match.group(1).strip()
                    logging.debug(f"      Extracted title from H1: {doc.metadata['title']}")
                else:
                    doc.metadata['title'] = "Untitled"

            # 1.6 Article URL Discovery (Heuristic)
            # We try to find the primary source link. 
            # 1. Check Front Matter first (already handled if 'url' exists in YAML)
            # 2. Otherwise, look for the first markdown link [text](url) in the body.
            if not doc.metadata.get('url'):
                # Regex: Look for [text](url) where url starts with http.
                # We use a negative lookbehind (?<!\!) to ensure we don't grab an image.
                url_match = re.search(r'(?<!\!)\[.*?\]\((https?://[^\s)]+)\)', clean_text)
                if url_match:
                    doc.metadata['url'] = url_match.group(1)
                    logging.debug(f"      Heuristic: Found source URL: {doc.metadata['url']}")

            # 2. Image Reference Discovery
            #
            # LOGIC NOTE: Image URI Extraction
            # We look for the standard Markdown pattern: ![Alt Text](path/to/img.png)
            # Group 1 = Alt Text, Group 2 = The original URI/Path.
            doc.images = [
                ImageRef(original_path=m.group(2), alt_text=m.group(1) or None, position=m.start())
                for m in re.finditer(r'!\[([^\]]*)\]\(([^)]+)\)', clean_text)
            ]
            
            if doc.images:
                logging.debug(f"      Found {len(doc.images)} image references.")

            # 3. Content Normalization
            #
            # LOGIC NOTE: Collapsing Vertical Whitespace
            # To ensure the Chunker gets high-density text, we reduce 3+ 
            # newlines down to 2. This prevents empty chunks or chunks 
            # containing only whitespace noise.
            doc.clean_content = re.sub(r'\n{3,}', '\n\n', clean_text)
            
        except Exception as e:
            logging.error(f"Critical failure in ParsingAgent: {e}")
            raise Exception(f"Parsing Agent failed: {str(e)}")
