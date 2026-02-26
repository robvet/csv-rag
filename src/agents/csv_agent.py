import csv
import uuid
from io import StringIO
from typing import List, Iterator
from src.models.record import CsvRecord

class CsvParsingAgent:
    def __init__(self, embed_columns: List[str] = None, extract_columns: List[str] = None):
        """
        Args:
            embed_columns: List of column names to combine for vector embedding. If None, uses all columns.
            extract_columns: List of column names to send to the LLM for entity extraction. If None, uses all columns.
        """
        self.embed_columns = embed_columns
        self.extract_columns = extract_columns

    def parse(self, csv_content: str) -> Iterator[CsvRecord]:
        """Parses CSV content and yields CsvRecords."""
        reader = csv.DictReader(StringIO(csv_content))
        
        for row in reader:
            # If columns aren't specified, use all columns
            embed_cols = self.embed_columns if self.embed_columns else list(row.keys())
            extract_cols = self.extract_columns if self.extract_columns else list(row.keys())

            # Safely extract and combine target columns
            embed_text = " ".join([str(row.get(col, "")) for col in embed_cols]).strip()
            extract_text = " ".join([str(row.get(col, "")) for col in extract_cols]).strip()

            # Skip empty rows
            if not embed_text and not extract_text:
                continue

            yield CsvRecord(
                id=str(uuid.uuid4()),
                raw_data=row,
                text_to_embed=embed_text,
                text_to_extract=extract_text
            )
