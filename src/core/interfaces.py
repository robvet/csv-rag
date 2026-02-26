from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

class IEmbeddingService(ABC):
    @abstractmethod
    async def embed_text(self, text: str) -> List[float]:
        """Generates a vector embedding for the given text."""
        pass

class ISearchIndex(ABC):
    @abstractmethod
    async def index_records(self, records: List[Dict[str, Any]]) -> bool:
        """Pushes a batch of formatted records to the search index."""
        pass

    @abstractmethod
    async def search(self, query_vector: List[float], keyword_query: Optional[str] = None) -> List[Dict[str, Any]]:
        """Performs a hybrid search (vector + keyword)."""
        pass
