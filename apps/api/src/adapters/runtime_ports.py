"""Runtime infrastructure port bindings for domain abstractions.

Wires concrete third-party drivers (httpx, boto3, asyncpg, tiktoken, fastembed)
into pure-domain registry hooks so the domain layer never imports external SDKs.
"""

from __future__ import annotations

from typing import Any

from src.domain.abstractions.io_ports import (
    register_http_client_factory,
    register_object_storage_factory,
    register_pg_cdc_connector,
)
from src.domain.abstractions.tokenizer import (
    register_colbert_model_loader,
    register_tokenizer_factory,
)


def _create_http_client(**kwargs: Any) -> Any:
    import httpx

    return httpx.AsyncClient(**kwargs)


def _create_object_storage_client(**kwargs: Any) -> Any:
    import boto3

    return boto3.client("s3", **kwargs)


async def _connect_pg_cdc(**kwargs: Any) -> Any:
    import asyncpg

    return await asyncpg.connect(**kwargs)


def _get_tokenizer(encoding_name: str = "cl100k_base") -> Any:
    import tiktoken
    from processing_core.tiktoken_cache import configure_tiktoken_cache

    configure_tiktoken_cache()
    return tiktoken.get_encoding(encoding_name)


def _load_colbert_model(model_name: str) -> Any:
    from fastembed.late_interaction import LateInteractionTextEmbedding

    return LateInteractionTextEmbedding(model_name=model_name)


def register_runtime_ports() -> None:
    """Register all concrete infrastructure factories with domain registries."""
    register_http_client_factory(_create_http_client)
    register_object_storage_factory(_create_object_storage_client)
    register_pg_cdc_connector(_connect_pg_cdc)
    register_tokenizer_factory(_get_tokenizer)
    register_colbert_model_loader(_load_colbert_model)
