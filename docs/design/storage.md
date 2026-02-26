## Usage

Azure Portal: 

 - Networking tab:
   - Public Network Access
   - Enable from select networks
   - Add IP Address to IPv4 Addresses (firewall)





Inbound documents got to the 'ingest' folder
Indexed documents to the 'indexed' folder
Images go to 'images' folder
failed documents to 'failed' folder


##Access

You need a data plane role, not just control plane roles. Owner lets you manage the storage account resource, but not access the data inside it.
Add one of these roles to yourself on the storage account:

Storage Blob Data Reader (read only)
Storage Blob Data Contributor (read/write)
Storage Blob Data Owner (full control)

Quick fix via Portal:

Storage account → Access Control (IAM) → Add role assignment
Pick "Storage Blob Data Contributor"
Assign to yourself



## Hierarchial 

thinking strategically, I could have one folder that all new documents are added into. Could receipt into that folder trigger an event for processing for a container app or function, and then when processing complete, move the document to another folder for storage?


✅ Yes — that strategic pattern absolutely works, and it’s a common Azure event-driven design: you can drop new documents into a landing folder in your ADLS Gen2 container, have an event trigger (via Event Grid) fire to kick off a Function or Container App job, then move the file to another folder once processing completes. 
Microsoft Learn
+2
Microsoft Learn
+2

🔁 How It Works (High-Level Flow)

Upload new docs into a “landing” directory

Your application writes files to e.g. incoming/ inside your ADLS Gen2 container.

Event Grid emits an event on file creation

With a hierarchical namespace (ADLS Gen2), file creation events like Microsoft.Storage.BlobCreated get published to Azure Event Grid and can be filtered by path/prefix. 
Microsoft Learn

A subscriber reacts to the event

Azure Function (via an Event Grid trigger) or a Container App endpoint subscribed to the event receives the notification and begins processing the file. 
Microsoft Learn
+1

In the Function case, you use the Event Grid trigger rather than the classic blob trigger when working with ADLS Gen2. 
Microsoft Learn

Process the file

The function or container app reads the blob (file), extracts/indexes text, writes results to your index/search store, and performs whatever business logic is required.

Move the file on success

After processing, the same function/container app renames/moves the file to a different directory (e.g., processed/) in ADLS Gen2.

Renaming a path in ADLS Gen2 is atomic and efficient because directories are real objects thanks to hierarchical namespace. You call a rename API (or SDK method) instead of copying-then-deleting. 
Stack Overflow

📌 Why This Pattern Is Good

Event-driven: No need to poll for new files; Event Grid pushes events with filtering based on path/container. 
Microsoft Learn

Decoupled processing: Functions or Container Apps scale independently based on event load.

Efficient state transition: Moving a file to processed/ makes it easy to keep landing vs. completed directories clean.

🛠 Notes

Ensure your event subscription includes filters for the folder prefix you care about (e.g., only trigger on incoming/). 
Microsoft Learn

With ADLS Gen2, use the Event Grid trigger instead of the classic blob trigger in Functions for reliable events. 
Microsoft Learn

Renaming/moving files in ADLS Gen2 is an atomic rename operation supported in the SDK/REST. 
Stack Overflow



Azure Event Grid can subscribe to BlobCreated events from ADLS Gen2 (HNS-enabled) and trigger Azure Functions or HTTP endpoints (including Container Apps), enabling event-driven processing and post-processing file moves via atomic rename.
Link: https://learn.microsoft.com/en-us/azure/storage/blobs/storage-blob-event-overview

Quote: “Azure Event Grid allows you to subscribe to blob storage events and react to them.”
Turn ID: turn1search1


┌───────────────────────────────┐
│  Producer App / Uploader      │
│  (API, UI, batch job, etc.)   │
└───────────────┬───────────────┘
                │  PUT file
                ▼
┌───────────────────────────────────────────┐
│ Azure Storage (ADLS Gen2, HNS enabled)    │
│ Container / FileSystem                    │
│                                           │
│  incoming/                                │
│    └── doc-123.pdf   ◄─── landing folder │
│                                           │
│  processed/                               │
│  failed/                                  │
└───────────────┬───────────────────────────┘
                │  BlobCreated event
                ▼
┌───────────────────────────────────────────┐
│ Azure Event Grid                           │
│  - Filter: container + prefix=incoming/   │
└───────────────┬───────────────────────────┘
                │  push event
                ▼
┌───────────────────────────────────────────┐
│ Processor                                  │
│  Option A: Azure Function (Event Grid trg)│
│  Option B: Container App (HTTP endpoint)  │
│                                           │
│  1. Read file from incoming/              │
│  2. Extract / chunk / enrich               │
│  3. Index into Search / Vector DB          │
│  4. Rename (atomic move)                   │
│       incoming/doc-123.pdf  ──►            │
│       processed/doc-123.pdf                │
│     (or failed/ on error)                  │
└───────────────────────────────────────────┘

Key architectural notes (why this works well):

Event-driven ingestion: no polling; path-filtered events only fire for incoming/.

Atomic move: ADLS Gen2 rename makes post-processing transitions cheap and safe.

Clear state via folders: incoming → processed/failed doubles as operational state.

Scales cleanly: Functions for bursty loads; Container Apps for heavier pipelines.




========== Extra Credit ===============


Idempotency


Azure Event Grid supports at-least-once delivery, requiring consumers to implement idempotency and retry handling, and ADLS Gen2 supports atomic rename for safe state transitions (e.g., incoming → processed/failed).
Link: https://learn.microsoft.com/en-us/azure/event-grid/event-delivery-schema

Quote: “Event Grid provides at-least-once delivery semantics.”
Turn ID: turn1search1

┌───────────────────────────────┐
│  Uploader / Producer          │
└───────────────┬───────────────┘
                │ PUT
                ▼
┌───────────────────────────────────────────┐
│ ADLS Gen2 (HNS enabled)                    │
│                                           │
│  incoming/                                │
│    └── doc-123.pdf                        │
│                                           │
│  processing/   (optional lock state)      │
│  processed/                               │
│  failed/                                  │
└───────────────┬───────────────────────────┘
                │ BlobCreated (incoming/*)
                ▼
┌───────────────────────────────────────────┐
│ Azure Event Grid                           │
│  - at-least-once delivery                 │
│  - prefix filter: incoming/               │
└───────────────┬───────────────────────────┘
                │
                ▼
┌───────────────────────────────────────────┐
│ Processor (Function or Container App)      │
│                                           │
│  Idempotency Guard                         │
│  ─────────────────────                    │
│  • Compute file fingerprint               │
│    (path + etag OR content hash)           │
│  • Check state store (Cosmos/Redis/Table) │
│  • If seen + completed → NOOP              │
│                                           │
│  Retry Logic                               │
│  ────────────                              │
│  • Transient failure → retry w/ backoff   │
│  • Max attempts (N) tracked per file      │
│                                           │
│  Poison Handling                           │
│  ─────────────                             │
│  • On permanent failure OR retries>N      │
│    rename → failed/doc-123.pdf             │
│  • Persist failure reason + stack trace   │
│                                           │
│  Success Path                              │
│  ────────────                              │
│  • Index / process                         │
│  • Atomic rename:                          │
│      incoming → processed                 │
└───────────────────────────────────────────┘


🔁 Idempotency (non-negotiable)

Why: Event Grid may deliver duplicates; scale-out may race.

How: Store a deterministic key (e.g., {filesystem}/{path}:{etag} or content hash) in a small state store.

Rule: Only one successful completion per key; all others short-circuit.

🔄 Retry strategy

Transient errors: network, throttling → retry with exponential backoff.

Attempt counter: persisted with the idempotency record (not in memory).

Visibility: optional processing/ rename at start to reduce duplicate work.

☠️ Poison-file handling

Definition: deterministic failures (corrupt PDF, unsupported format, schema violation).

Action: after N attempts, atomic rename to failed/ and persist diagnostics.

Benefit: keeps incoming/ clean and prevents infinite reprocessing loops.

📌 Practical defaults

Attempts: 3–5

Idempotency key: path + etag (cheap) or content hash (stronger)

State store TTL: 30–90 days (enough to cover retries/replays)