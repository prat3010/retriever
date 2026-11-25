"""Pure-domain I/O transport and persistence port protocols.

Domain connectors and dispatchers depend only on these abstract protocols and
registry hooks. Concrete infrastructure adapters (httpx, boto3, asyncpg) register
themselves at application startup via ``src.adapters``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol


class HttpResponseProtocol(Protocol):
    """Minimal HTTP response interface required by domain connectors."""

    status_code: int
    text: str
    content: bytes
    headers: Any

    def json(self) -> Any: ...

    def raise_for_status(self) -> Any: ...


class AsyncHttpClientProtocol(Protocol):
    """Minimal async HTTP client context-manager interface."""

    async def __aenter__(self) -> AsyncHttpClientProtocol: ...

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> Any: ...

    async def get(self, url: str, **kwargs: Any) -> HttpResponseProtocol: ...

    async def post(self, url: str, **kwargs: Any) -> HttpResponseProtocol: ...


HttpClientFactory = Callable[..., AsyncHttpClientProtocol]
ObjectStorageFactory = Callable[..., Any]
PgCdcConnector = Callable[..., Any]

_http_client_factory: HttpClientFactory | None = None
_object_storage_factory: ObjectStorageFactory | None = None
_pg_cdc_connector: PgCdcConnector | None = None


def register_http_client_factory(factory: HttpClientFactory) -> None:
    """Register the infrastructure async HTTP client factory."""
    global _http_client_factory
    _http_client_factory = factory


def create_http_client(**kwargs: Any) -> AsyncHttpClientProtocol:
    """Instantiate an async HTTP client via the registered adapter factory."""
    if _http_client_factory is None:
        raise RuntimeError(
            "HTTP client adapter is not registered. Import 'src.adapters' or inject an explicit factory."
        )
    return _http_client_factory(**kwargs)


def register_object_storage_factory(factory: ObjectStorageFactory) -> None:
    """Register the infrastructure object storage client factory."""
    global _object_storage_factory
    _object_storage_factory = factory


def create_object_storage_client(**kwargs: Any) -> Any:
    """Instantiate an object storage client via the registered adapter factory."""
    if _object_storage_factory is None:
        raise RuntimeError(
            "Object storage adapter is not registered. Import 'src.adapters' before invoking live S3 sync."
        )
    return _object_storage_factory(**kwargs)


def register_pg_cdc_connector(connector: PgCdcConnector) -> None:
    """Register the infrastructure PostgreSQL CDC async connection factory."""
    global _pg_cdc_connector
    _pg_cdc_connector = connector


async def connect_pg_cdc(**kwargs: Any) -> Any:
    """Open a PostgreSQL connection via the registered CDC adapter."""
    if _pg_cdc_connector is None:
        raise RuntimeError(
            "PostgreSQL CDC adapter is not registered. Import 'src.adapters' before invoking live CDC sync."
        )
    return await _pg_cdc_connector(**kwargs)
