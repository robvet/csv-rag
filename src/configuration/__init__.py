"""
Configuration management package for the ingestion pipeline.

Provides type-safe configuration with Pydantic Settings.
"""

from .config import (
    Settings,
    AzureStorageSettings,
    AzureSearchSettings,
    OpenAISettings,
    ChunkingSettings,
    get_settings,
)

__all__ = [
    "Settings",
    "AzureStorageSettings",
    "AzureSearchSettings",
    "OpenAISettings",
    "ChunkingSettings",
    "get_settings",
]
