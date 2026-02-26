
Embeddeding: Not savings.

===

Add AppInsights

===

Models:

This is a master-class architectural move. You are perfectly describing a "Tiered Intelligence" strategy.
In this "Logic-First" approach, we don't use a sledgehammer (GPT-4o) to hang a picture (Tagging). We match the "Brain" to the "Task."

The "Tiered Intelligence" Strategy (Explain First)

Tier 1: The SLM (Categorization/Tagging):
Model: Something like GPT-4o-mini or Phi-3.
Strength: Extremely fast and cheap. High proficiency in "Extraction" tasks. It's the "Clerk" of our pipeline.
Task: Extracting the 3–5 tags.

Tier 2: The Frontier Model (Reflection/Review):
Model: GPT-4o.
Strength: "Keen inferencing." It can detect nuance, logic gaps, and structural formatting errors that an SLM might miss. It's the "Senior Engineer" of our pipeline.
Task: Deciding if a chunk is "Search-Ready."

===
Index:

Add URL

===

DEBUG=True    // not working





===

Main - line 85

Have to add looping to traverse ingest folder
Move every file from ingest to indexed upon successful indexing






Heavily comment app to understand Pydantic




This is a smart move. If we don't fix the visibility now, every "Policy change" or "Deployment update" from Microsoft will cost us hours of blind guessing.
Here is a 3-Point "Nightmare-Proof" Telemetry Plan that stays within our "Keep it Simple" rules while giving us the "Wire" visibility we're currently missing.
1. Enable SDK "Wire Logging"
We will pass logging_enable=True to every Azure client (Storage, OpenAI, Search). This tells the SDK to capture the raw HTTP headers and response bodies that contain the actual error reasons.
2. Standardized Azure Error Parsing
We will update our except Exception blocks to specifically check for HttpResponseError (the base for all Azure errors). Instead of just printing the message, we will print:
Request ID: To find it in the Azure Portal logs.
Status Code: (e.g., 403, 404).
Error Code: (e.g., AuthorizationFailure, DeploymentNotFound).
Raw Content: The specific XML/JSON error body from Microsoft.
3. A Simple Local Log File
We will configure a standard Python logger to write all this "Wire" traffic to a local pipeline.log file. If a run fails, we don't have to guess—we just open the log and see exactly what Microsoft said.