from typing import List, Any
from src.models.record import CsvRecord
from src.agents.csv_agent import CsvParsingAgent
from src.core.interfaces import IEmbeddingService, ISearchIndex

class CsvOrchestrator:
    def __init__(
        self, 
        parser: CsvParsingAgent, 
        embedder: IEmbeddingService, 
        indexer: ISearchIndex,
        tagger: Any  # Replace 'Any' with your actual TaggingAgent type
    ):
        self.parser = parser
        self.embedder = embedder
        self.indexer = indexer
        self.tagger = tagger

    async def run(self, csv_content: str, batch_size: int = 100) -> int:
        """
        Processes the CSV content and pushes it to the search index.
        Returns the number of records successfully indexed.
        """
        records_iterator = self.parser.parse(csv_content)
        batch: List[dict] = []
        total_indexed = 0

        for record in records_iterator:
            # 1. Extract Entities (Keywords)
            if record.text_to_extract:
                # Assuming tagger has a method to extract a list of strings
                # Adjust this call based on your actual TaggingAgent implementation
                record.entities = await self.tagger.extract_entities(record.text_to_extract)

            # 2. Generate Embeddings
            if record.text_to_embed:
                record.embedding = await self.embedder.embed_text(record.text_to_embed)

            # 3. Format for Search Index
            # Map to the existing IndexingAgent schema
            import json
            index_document = {
                "id": record.id,
                "content": record.text_to_embed + "\n\nRaw Data: " + json.dumps(record.raw_data),
                "tags": record.entities,
                "embedding": record.embedding,
                "title": f"CSV Record {record.id}",
                "source_file": "csv_upload",
                "heading": "CSV Row"
            }
            batch.append(index_document)

            # 4. Push in batches
            if len(batch) >= batch_size:
                await self.indexer.index_records(batch)
                total_indexed += len(batch)
                batch.clear()

        # Push any remaining records
        if batch:
            await self.indexer.index_records(batch)
            total_indexed += len(batch)

        return total_indexed
