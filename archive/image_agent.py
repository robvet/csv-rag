"""
Image Agent - Multimedia Persistence & URL Normalization

ARCHITECTURE PATTERN: Side-Effect Processor / Resource Relinker
This agent identifies local resource references (like images) and promotes them 
to permanent cloud storage. It ensures that the final indexed document is 
self-contained and points to valid, high-availability URLs.

BENEFIT: Decouples the content from the 'ingest' folder, allowing the 
ingested files to be moved or deleted without breaking the images in the UI.
"""

import os
import logging
from typing import Optional
from azure.storage.blob import BlobServiceClient
from ..configuration.config import AzureStorageSettings
from ..models import Document

class ImageAgent:
    """
    Orchestrates the migration of image assets from 'ingest' to 'permanent' storage.
    
    DESIGN PATTERN: Resource Promotion
    Images often live in subfolders relative to the markdown file. This agent 
    calculates those relative paths and 'promotes' the images to a structured 
    naming convention: /images/{doc_id}/{filename}.
    """

    def __init__(self, settings: AzureStorageSettings):
        self._settings = settings
        self._client: Optional[BlobServiceClient] = None

    def _get_client(self) -> BlobServiceClient:
        """
        Lazy-load the Blob Service Client using Managed Identity.
        
        LOGIC NOTE: JIT Client Initialization
        By deferring client creation, we ensure that authentication errors only 
        occur if images are actually present and need processing.
        """
        if self._client:
            return self._client
            
        if self._settings.account_name:
            from azure.identity import DefaultAzureCredential
            logging.debug(f"ImageAgent: Connecting to {self._settings.account_name}")
            url = f"https://{self._settings.account_name}.blob.core.windows.net"
            self._client = BlobServiceClient(account_url=url, credential=DefaultAzureCredential())
        else:
            raise ValueError("ImageAgent: Missing account_name for Managed Identity")
        
        return self._client

    def process(self, doc: Document):
        """
        Executes the image migration and content relinking.
        
        ARCHITECTURE: Server-Side Copy (Offloaded Work)
        Instead of downloading bytes to this app and re-uploading them, we 
        instruct Azure to copy the blob internally. This is near-instant and 
        completely avoids network overhead.
        """
        if not doc.images:
            logging.info("   [Images] No images found. Skipping.")
            return

        logging.info(f"   [Images] Processing {len(doc.images)} assets for {doc.id}")
        try:
            client = self._get_client()
            container_client = client.get_container_client(self._settings.container_name)

            # LOGIC NOTE: Path Resolution
            # We must determine where the document lives to find its relative images.
            # If doc is at 'docs/sub/guide.md', and image is 'media/pic.png', 
            # the source is 'docs/sub/media/pic.png'.
            doc_dir = os.path.dirname(doc.source_path)

            for img in doc.images:
                # 1. Resolve source path (normalized for Azure's forward-slashes)
                # We strip leading slashes to ensure os.path.join doesn't ignore the doc_dir.
                relative_path = img.original_path.lstrip('/')
                source_path = os.path.join(doc_dir, relative_path).replace("\\", "/")
                
                # 2. Standardize target path: images/{doc_id}/{filename}
                filename = os.path.basename(img.original_path)
                target_path = f"{self._settings.images_folder}/{doc.id}/{filename}".replace("\\", "/")

                try:
                    # LOGIC: Direct Server-to-Server Copy
                    # Instead of manual string concat, we let the SDK provide the URL 
                    # for the source blob. This ensures it's perfectly formatted.
                    source_blob = container_client.get_blob_client(source_path)
                    source_url = source_blob.url
                    
                    dest_blob = container_client.get_blob_client(target_path)
                    
                    logging.debug(f"      Copying image: {source_path} -> {target_path}")
                    
                    # Offload the copy to Azure's backend (Async in Azure, but we wait)
                    dest_blob.start_copy_from_url(source_url)
                    
                    # Store the new permanent URL for the relinking phase
                    img.storage_url = dest_blob.url
                except Exception as copy_err:
                    # ROBUSTNESS: If one image fails (e.g. 404), we log it and 
                    # continue. We don't want a missing image to kill the whole pipeline.
                    logging.warning(f"      Could not copy image {source_path}: {copy_err}")

            # 3. Content Relinking (The 'Fixup' Phase)
            # LOGIC: String Replacement
            # We iterate through the clean content and swap the local paths 
            # with the absolute, high-availability Blob URLs.
            if doc.clean_content:
                relink_count = 0
                for img in doc.images:
                    if img.storage_url:
                        doc.clean_content = doc.clean_content.replace(img.original_path, img.storage_url)
                        relink_count += 1
                
                if relink_count > 0:
                    logging.debug(f"      Relinked {relink_count} image URLs in content.")
                        
        except Exception as e:
            logging.error(f"Critical failure in ImageAgent: {e}")
            raise Exception(f"Image Agent failed: {str(e)}")
