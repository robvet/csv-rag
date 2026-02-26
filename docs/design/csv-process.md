Here is the step-by-step execution flow for the new CSV ingestion pipeline. The architecture follows an Orchestrator-Agent pattern, where the Orchestrator acts as the manager and the Agents act as specialized workers.

1. Application Startup (main.py)
The flow begins when the application server is started.

What happens: main.py acts as the startup class. It initializes the FastAPI application, loads environment variables, and registers the API routes defined in routes.py. It then starts the Uvicorn server to listen for incoming requests.

2. The Entry Point: API Request (routes.py)
The flow continues when a client sends an HTTP POST request to the /api/v1/ingest/csv endpoint.

What happens: FastAPI receives the request payload (the raw CSV string, which columns to embed, and which columns to extract entities from) and validates it using the CsvIngestionRequest Pydantic model.
3. Initialization & Dependency Injection (routes.py)
Before processing the data, the endpoint sets up the "workers".

What happens: It reads your environment settings and instantiates the specialized agents:
CsvParsingAgent: Knows how to read CSVs.
EmbeddingAgent: Knows how to talk to Azure OpenAI to get vectors.
IndexingAgent: Knows how to talk to Azure AI Search.
TaggingAgent: Knows how to use a Small Language Model (SLM) to extract keywords.
It then passes all these agents into the CsvOrchestrator. This is Dependency Injection—the orchestrator doesn't care how the agents work, just that they fulfill their contracts.
4. The Orchestrator Takes Over (csv_orchestrator.py)
The endpoint calls await orchestrator.run(request.content). The orchestrator now coordinates the entire pipeline.

What happens: It first calls self.parser.parse(csv_content).
5. Parsing the CSV (csv_agent.py)
The CsvParsingAgent processes the raw string.

What happens: It reads the CSV row by row. For each row, it creates a CsvRecord data object (defined in record.py).
It looks at the embed_columns and extract_columns you requested and concatenates those specific fields into text_to_embed and text_to_extract. It yields these records back to the orchestrator one by one.
6. The Enrichment Loop (csv_orchestrator.py)
For every CsvRecord yielded by the parser, the orchestrator passes it down the assembly line:

Entity Extraction: It sends the text_to_extract to the TaggingAgent. The agent prompts an SLM (like GPT-4o-mini) to find people, places, or keywords, and returns a list of tags.
Vectorization: It sends the text_to_embed to the EmbeddingAgent. The agent calls the Azure OpenAI embedding model and returns a numerical array (vector) representing the semantic meaning of the text.
Formatting: The orchestrator takes the original data, the new tags, and the new vector, and packages them into a dictionary (index_document) that perfectly matches your Azure AI Search schema.
7. Batch Indexing (indexing_agent.py)
To be efficient, the orchestrator doesn't send records to Azure Search one at a time. It collects them in a batch list.

What happens: Once the batch hits 100 records (or the CSV ends), the orchestrator calls await self.indexer.index_records(batch).
The IndexingAgent checks to make sure the Search Index exists, and then pushes the entire batch of documents into Azure AI Search in a single network call.
8. Completion (routes.py)
What happens: Once the loop finishes, the orchestrator returns the total number of records it successfully indexed. The FastAPI endpoint wraps this number in a CsvIngestionResponse and sends a 200 OK JSON response back to the client.