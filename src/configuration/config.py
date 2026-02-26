"""
Configuration Management - Type-Safe Environment Handling

-------------------------------------------------------------------------------
VISUAL GUIDE FOR THE NOVICE:
-------------------------------------------------------------------------------
1. YOUR .ENV FILE:  AZURE_STORAGE_ACCOUNT_NAME="my_storage_account" (Raw Text)
2. THE ALIAS:       validation_alias="AZURE_STORAGE_ACCOUNT_NAME"   (The Bridge)
3. YOUR CODE:       account_name: str                               (The Typed Variable)
-------------------------------------------------------------------------------

ARCHITECTURE PATTERN: Fail-Fast Configuration
This module uses Pydantic V2 to transform raw strings from a .env file 
into structured, typed Python objects. 

WHY WE USE THIS:
- It catches typos in your .env file immediately.
- It converts strings (like "1000") into actual numbers (1000) for you.
- It provides "IntelliSense" (autofill) for your settings everywhere in the app.
"""

import logging
from functools import lru_cache
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# -----------------------------------------------------------------------------
# PYDANTIC VOCABULARY:
# - BaseSettings: A special Pydantic class that knows how to read .env files.
# - validation_alias: The EXACT name of the variable in your .env file.
# - default: The value to use if the variable is MISSING from your .env.
# - Mandatory Field: A variable with NO default (app crashes if missing).
# -----------------------------------------------------------------------------

class AzureStorageSettings(BaseSettings):
    """
    Settings for Azure Blob Storage.
    
    LOGIC NOTE: By not providing a 'default' for account_name, we make it 
    MANDATORY. The app will fail to start if this isn't in your .env.
    """
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    
    # Bridge: AZURE_STORAGE_ACCOUNT_NAME (in .env) -> account_name (in code)
    account_name: str = Field(validation_alias="AZURE_STORAGE_ACCOUNT_NAME")
    
    # These have defaults, so they are OPTIONAL in your .env file.
    container_name: str = Field(default="documents", validation_alias="AZURE_STORAGE_CONTAINER_NAME")
    ingest_folder: str = Field(default="ingest", validation_alias="AZURE_STORAGE_INGEST_FOLDER")
    processed_folder: str = Field(default="indexed", validation_alias="AZURE_STORAGE_PROCESSED_FOLDER")
    failed_folder: str = Field(default="failed", validation_alias="AZURE_STORAGE_FAILED_FOLDER")
    images_folder: str = Field(default="images", validation_alias="AZURE_STORAGE_IMAGES_FOLDER")
    
    # Optional[str] means this variable is allowed to be empty (None).
    connection_string: Optional[str] = Field(default=None, validation_alias="AZURE_STORAGE_CONNECTION_STRING")


class AzureSearchSettings(BaseSettings):
    """Configuration for Azure AI Search connectivity."""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    
    endpoint: str = Field(validation_alias="AZURE_SEARCH_ENDPOINT")
    api_key: str = Field(validation_alias="AZURE_SEARCH_API_KEY")
    index_name: str = Field(default="content-index", validation_alias="AZURE_SEARCH_INDEX_NAME")


class OpenAISettings(BaseSettings):
    """Configuration for Vector Generation and AI Agents."""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    
    api_key: str = Field(validation_alias="OPENAI_API_KEY")
    azure_endpoint: str = Field(validation_alias="OPENAI_AZURE_ENDPOINT")
    
    # LOGIC NOTE: Tiered Intelligence
    # We map specific deployments to specific cognitive roles.
    reflection_deployment: str = Field(validation_alias="OPENAI_REFLECTION_DEPLOYMENT") # Frontier
    tagging_deployment: str = Field(validation_alias="OPENAI_TAGGING_DEPLOYMENT")       # SLM
    embedding_deployment: str = Field(validation_alias="OPENAI_EMBEDDING_DEPLOYMENT")   # Vectorizer
    
    # TYPE CASTING: Pydantic converts the "1536" string from .env into a real Integer.
    embedding_model: str = Field(default="text-embedding-3-small", validation_alias="OPENAI_EMBEDDING_MODEL")
    embedding_dimensions: int = Field(default=1536, validation_alias="OPENAI_EMBEDDING_DIMENSIONS")


class ChunkingSettings(BaseSettings):
    """Algorithm parameters for document splitting."""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    
    max_chunk_size: int = Field(default=1000, validation_alias="CHUNKING_MAX_CHUNK_SIZE")
    chunk_overlap: int = Field(default=200, validation_alias="CHUNKING_CHUNK_OVERLAP")
    min_chunk_size: int = Field(default=100, validation_alias="CHUNKING_MIN_CHUNK_SIZE")


class LocalIngestSettings(BaseSettings):
    """Settings for local developer CSV ingestion."""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    
    enabled: bool = Field(default=False, validation_alias="LOCAL_INGEST_ENABLED")
    ingest_path: str = Field(default="./data/ingest", validation_alias="LOCAL_INGEST_PATH")
    processed_path: str = Field(default="./data/processed", validation_alias="LOCAL_PROCESSED_PATH")
    failed_path: str = Field(default="./data/failed", validation_alias="LOCAL_FAILED_PATH")


class Settings(BaseSettings):
    """
    The Master Settings Object.
    
    DESIGN PATTERN: Composition
    We group related settings together. Instead of 'settings.AZURE_SEARCH_ENDPOINT', 
    we use 'settings.azure_search.endpoint'. This makes the code much cleaner.
    """
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
    
    # Global Azure Identity (Required for Managed Identity)
    azure_tenant_id: str = Field(
        validation_alias="AZURE_TENANT_ID",
        description="Azure AD tenant ID used for authentication"
    )
    
    debug: bool = Field(default=False, validation_alias="DEBUG")
    
    # SUB-OBJECTS: These are filled by the classes defined above.
    azure_storage: AzureStorageSettings = Field(default_factory=AzureStorageSettings)
    azure_search: AzureSearchSettings = Field(default_factory=AzureSearchSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    chunking: ChunkingSettings = Field(default_factory=ChunkingSettings)
    local_ingest: LocalIngestSettings = Field(default_factory=LocalIngestSettings)


@lru_cache()
def get_settings() -> Settings:
    """
    Returns a cached version of the settings.
    
    DESIGN PATTERN: Singleton
    The '@lru_cache' ensures that we only read the .env file ONCE. 
    Every other time we call this, it just gives us the object already in memory.
    """
    try:
        # Pydantic validates everything right here.
        return Settings()
    except Exception as e:
        # If any validation fails, we provide a clear, beginner-friendly error.
        print(f"\n--- FATAL CONFIGURATION ERROR ---")
        print(f"One or more required variables are missing from your .env file.")
        print(f"Details: {e}\n")
        raise
