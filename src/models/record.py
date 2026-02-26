from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

class CsvRecord(BaseModel):
    id: str
    raw_data: Dict[str, Any]  # The original row data
    text_to_embed: str        # The concatenated columns to embed
    text_to_extract: str      # The columns to send for entity extraction
    entities: List[str] = Field(default_factory=list)
    embedding: Optional[List[float]] = None
