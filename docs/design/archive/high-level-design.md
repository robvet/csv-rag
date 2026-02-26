# Ingestion Pipeline – Overall Plan

## Pipeline Steps

| Step | Component                 | Description                                      | Status   |
|------|---------------------------|--------------------------------------------------|----------|
| 1    | Project Structure & Config| Folders, DI, config, telemetry, models           | ✅ Complete |
| 2    | Document Loader           | Load docs from Azure Blob Storage                | ✅ Complete |
| 3    | Parser                    | Parse markdown/content, extract structure        | Pending  |
| 4    | Cleanser                  | Clean text, normalize, remove artifacts          | Pending  |
| 5    | Chunker                   | Split content into semantic chunks               | Pending  |
| 6    | Embedder                  | Generate embeddings via Azure OpenAI             | Pending  |
| 7    | Indexer                   | Add chunks to Azure AI Search index              | Pending  |
| 8    | Image Handler             | Extract, store, and reference images             | Pending  |

## Pipeline Flow

```text
Azure Blob (ingest/)
        ↓
Load → Parse → Cleanse → Chunk → Embed → Index → Azure AI Search
                            ↓
                   Image Handler → Azure Blob (images/)
