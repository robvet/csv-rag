"""
Ingest Agent - Azure Storage Document Loader

ARCHITECTURE PATTERN: Gateway / Data Access Object (DAO)
This agent acts as the exclusive bridge between the pipeline and Azure Blob Storage.
By centralizing all storage logic here, we ensure that if we ever switch to 
AWS S3 or Local File System, only this class needs to change.
"""

import hashlib
import logging
import os
from typing import List, Optional
from azure.storage.blob import BlobServiceClient, ContainerClient
from azure.core.exceptions import ResourceNotFoundError

from ..configuration.config import AzureStorageSettings
from ..models import Document

class IngestAgent:
    """
    Handles the discovery, retrieval, and lifecycle of blobs in Azure.
    """
    
    def __init__(self, settings: AzureStorageSettings):
        self._settings = settings
        self._client: Optional[BlobServiceClient] = None

    def _get_client(self) -> BlobServiceClient:
        """
        Lazy-load the Blob Service Client.
        
        LOGIC NOTE: JIT (Just-In-Time) Client Loading
        Creating SDK clients is expensive. We only create the 'BlobServiceClient' 
        when the first request (load, list, or move) is actually made.
        """
        if self._client:
            return self._client
            
        try:
            # FLEXIBILITY: We support both local dev (Connection String) 
            # and production (Managed Identity/DefaultAzureCredential).
            if self._settings.connection_string:
                logging.debug("Connecting via Connection String...")
                self._client = BlobServiceClient.from_connection_string(self._settings.connection_string)
            elif self._settings.account_name:
                from azure.identity import DefaultAzureCredential
                logging.debug(f"Connecting via Managed Identity: {self._settings.account_name}")
                url = f"https://{self._settings.account_name}.blob.core.windows.net"
                self._client = BlobServiceClient(account_url=url, credential=DefaultAzureCredential())
            else:
                raise ValueError("Missing storage configuration: set connection_string or account_name")
        except Exception as e:
            logging.error(f"Failed to initialize BlobServiceClient: {e}")
            raise

        return self._client

    def _get_container_client(self) -> ContainerClient:
        """Helper to get a client scoped to our specific container."""
        return self._get_client().get_container_client(self._settings.container_name)

    def load_raw(self, source_path: str) -> str:
        """
        Downloads a blob and returns its raw string content.
        """
        logging.info(f"   [Ingest] Downloading raw: {source_path}")
        try:
            container_client = self._get_container_client()
            blob_client = container_client.get_blob_client(source_path)
            download_stream = blob_client.download_blob()
            return download_stream.readall().decode('utf-8')
        except ResourceNotFoundError:
            raise Exception(f"Blob not found: {source_path}")
        except Exception as e:
            raise Exception(f"Azure Storage Error: {str(e)}")

    def load(self, source_path: str) -> Document:
        """
        Downloads a markdown blob and transforms it into a Document object.
        
        LOGIC NOTE: Deterministic ID Generation
        We use an MD5 hash of the source path to create a consistent, 8-character 
        ID for the document. This ensures that if we re-process the same file, 
        it gets the same ID, preventing duplicates in the search index.
        """
        logging.info(f"   [Ingest] Downloading: {source_path}")
        try:
            container_client = self._get_container_client()
            blob_client = container_client.get_blob_client(source_path)
            
            download_stream = blob_client.download_blob()
            content = download_stream.readall().decode('utf-8')
            
            # Extract properties (Metadata) to enrich the search experience
            properties = blob_client.get_blob_properties()
            doc_id = hashlib.md5(source_path.encode()).hexdigest()[:8]
            
            return Document(
                id=f"doc-{doc_id}",
                source_path=source_path,
                raw_content=content,
                metadata={
                    "source": f"azure://{self._settings.container_name}/{source_path}",
                    "created_date": properties.creation_time,
                    "blob_size": properties.size,
                    "content_type": properties.content_settings.content_type,
                    "etag": properties.etag,
                }
            )
        except ResourceNotFoundError:
            raise Exception(f"Blob not found: {source_path}")
        except Exception as e:
            raise Exception(f"Azure Storage Error: {str(e)}")

    def list_documents(self, prefix: str, extension: str = '.md') -> List[str]:
        """
        Utility to list files in the container.
        
        LOGIC NOTE: ADLS Gen2 Hierarchical Namespaces
        In Azure Storage, 'folders' don't actually exist unless Hierarchical 
        Namespace is enabled. Otherwise, they are just 'prefixes' in the name.
        This method works for both by filtering based on the name start.
        """
        try:
            container_client = self._get_container_client()
            blobs = container_client.list_blobs(name_starts_with=prefix)
            return [b.name for b in blobs if b.name.lower().endswith(extension)]
        except Exception as e:
            raise Exception(f"Failed to list documents: {str(e)}")

    def move_to_processed(self, source_path: str):
        """Moves a successfully processed blob to the 'indexed' folder."""
        filename = os.path.basename(source_path)
        target_path = f"{self._settings.processed_folder}/{filename}"
        self._move_blob(source_path, target_path)
        logging.info(f"   [Lifecycle] Moved to: {target_path}")

    def move_to_failed(self, source_path: str, reason: str):
        """Moves a failed blob to the 'failed' folder."""
        filename = os.path.basename(source_path)
        target_path = f"{self._settings.failed_folder}/{filename}"
        self._move_blob(source_path, target_path)
        logging.warning(f"   [Lifecycle] Moved to FAILED: {target_path} | Reason: {reason}")

    def _move_blob(self, source_path: str, target_path: str):
        """
        Internal helper to copy and then delete a blob.
        
        LOGIC NOTE: The 'Move' Pattern
        Azure Blob Storage doesn't have a 'rename' or 'move' command for blobs. 
        We must: 1. Start a server-side copy, 2. Wait for it (implicit here), 
        and 3. Delete the original.
        """
        try:
            container_client = self._get_container_client()
            source_blob = container_client.get_blob_client(source_path)
            dest_blob = container_client.get_blob_client(target_path)

            # Start copy (Server-side, very fast)
            dest_blob.start_copy_from_url(source_blob.url)
            
            # Delete original to complete the 'move'
            source_blob.delete_blob()
        except Exception as e:
            logging.error(f"Failed to move blob from {source_path} to {target_path}: {e}")

    def upload(self, filename: str, content: bytes) -> str:
        """
        Uploads raw file content to the 'ingest' folder.
        
        Returns:
            The full source_path (blob name) of the uploaded file.
        """
        try:
            # Construct the path: e.g., "ingest/my_file.md"
            source_path = f"{self._settings.ingest_folder}/{filename}"
            logging.info(f"   [Ingest] Uploading to: {source_path}")
            
            container_client = self._get_container_client()
            blob_client = container_client.get_blob_client(source_path)
            
            # overwrite=True allows re-uploading the same file for testing
            blob_client.upload_blob(content, overwrite=True)
            
            return source_path
        except Exception as e:
            logging.error(f"Failed to upload {filename} to Azure: {e}")
            raise Exception(f"Upload Error: {str(e)}")
            # We don't raise here because failing a move shouldn't necessarily 
            # crash the whole pipeline, but we log it for the operator.
