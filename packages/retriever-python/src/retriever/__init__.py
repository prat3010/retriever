"""Retriever Python Client SDK."""

from retriever.client import AsyncRetrieverClient, RetrieverClient
from retriever.exceptions import (
    ApiRequestError,
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitExceededError,
    RetrieverError,
)
from retriever.models import (
    CognitiveMemoryNode,
    DocumentResponse,
    McpToolDefinition,
    ReActEvent,
    SearchResponse,
    SearchResultItem,
    SwarmDebateResult,
)

__version__ = "1.0.0"

__all__ = [
    "RetrieverClient",
    "AsyncRetrieverClient",
    "RetrieverError",
    "AuthenticationError",
    "PermissionDeniedError",
    "NotFoundError",
    "RateLimitExceededError",
    "ApiRequestError",
    "SearchResponse",
    "SearchResultItem",
    "DocumentResponse",
    "ReActEvent",
    "CognitiveMemoryNode",
    "SwarmDebateResult",
    "McpToolDefinition",
]
