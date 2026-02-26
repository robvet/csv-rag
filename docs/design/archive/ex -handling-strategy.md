In Try/Catch at bottom of main, if ex thrown in child agent, the ex gets caught there and then again at bottom of main (the except clause)?

Great question! This is a key part of the "Graceful Degradation" pattern we implemented.
The short answer is: No, it does not get caught twice.

Here is exactly what happens if a child agent (like EmbeddingAgent) throws an error:
- The Agent throws the exception: (e.g., raise Exception("403 Unauthorized")).
- The Orchestrator catches it first: In orchestrator.py, we have a try/except block specifically designed to "swallow" the error.
- It marks the PipelineRun as status="failed".
- It records the error message into the StepTrace.
- It returns the run object to main.py instead of re-raising the error.
- Main receives the result: Because the orchestrator returned a valid object (even though it failed), the try/except block at the bottom of main.py never sees the error.
- Main prints the summary: main.py continues to the summary section, sees that run_results.status == "failed", and returns exit 1 to the OS.

Why do we do this?
- If we let the exception bubble all the way to the bottom of main.py, the program would crash instantly. - We wouldn't get to see the "Pipeline Summary" or the timing traces for the steps that did work.
- By catching it in the Orchestrator, we "save" the diagnostic data so you can see exactly where it failed (e.g., "Ingest: OK, Parse: OK, Embed: FAILED").

So what is the except in main.py for?
- That block is for FATAL BOOTSTRAP ERRORS. It only runs if something breaks before the pipeline even starts, such as:
- Your .env file is missing a mandatory key (Pydantic throws a ValidationError).
- The list_documents() call fails (e.g., No internet connection at all).