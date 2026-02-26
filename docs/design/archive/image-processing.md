
The logic we just fixed in ImageAgent is designed to do exactly that. Here is the flow:
Parse: The ParsingAgent finds those Markdown image tags like ![](the-agentic-web/a9b47b13-c8db-4a0f-9092-aa523cd1fcc6.png).
Locate: Because the markdown file is in ingest/the-agentic-web.md, the ImageAgent now correctly looks for the image in the subfolder: ingest/the-agentic-web/a9b47b13-c8db-4a0f-9092-aa523cd1fcc6.png.
Transfer: It uses a "Server-Side Copy" to move that image from the ingest folder to your permanent images folder in the storage account.
Reference: It updates the ImageRef model with the new storage_url pointing to the permanent location.
One important detail:
Currently, the Markdown text itself is NOT updated with the new URLs. The ImageRef model knows the new URL, but the doc.clean_content still has the old local path.
If you want to use these images later (e.g., in a UI or a PDF), we should add a step to "Relink" the images in the text.
Shall I add a "Relink" step to the Image Agent? (It would replace the local path with the new Azure Blob URL in the markdown text).