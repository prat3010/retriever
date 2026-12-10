"""Per-tenant SQLite edge engine registry (DP-004).

A single shared in-memory database let any tenant read chunks another tenant
had loaded. Engines are now keyed by tenant and persisted to one file per
tenant, with a bounded LRU so a long-running process cannot grow without limit.
"""

import logging
import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

from src.adapters.edge_sync.sqlite_edge_engine import SqliteEdgeEngine
from src.domain.edge_sync.fusion_ranker import EdgeFusionRanker

logger = logging.getLogger(__name__)

_SAFE_TENANT_RE = re.compile(r"[^A-Za-z0-9_.-]")


class EdgeEngineRegistry:
    """Bounded, tenant-scoped cache of SQLite edge engines."""

    def __init__(
        self,
        base_dir: str = "./data/edge",
        max_tenants: int = 8,
        idle_ttl_seconds: float = 1800.0,
        ranker: EdgeFusionRanker | None = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.max_tenants = max(1, max_tenants)
        self.idle_ttl_seconds = idle_ttl_seconds
        self.ranker = ranker or EdgeFusionRanker(rrf_k=60)
        self._engines: OrderedDict[str, tuple[SqliteEdgeEngine, float]] = OrderedDict()
        self._lock = threading.Lock()

    def _path_for(self, tenant_id: str) -> Path:
        safe = _SAFE_TENANT_RE.sub("_", tenant_id)
        return self.base_dir / f"{safe}.sqlite"

    def _evict_locked(self, now: float) -> None:
        expired = [
            tenant
            for tenant, (_, last_used) in self._engines.items()
            if now - last_used > self.idle_ttl_seconds
        ]
        for tenant in expired:
            self._engines.pop(tenant, None)
        while len(self._engines) >= self.max_tenants:
            self._engines.popitem(last=False)

    def get(self, tenant_id: str) -> SqliteEdgeEngine:
        if not tenant_id:
            raise ValueError("tenant_id is required to resolve an edge engine")
        now = time.monotonic()
        with self._lock:
            self._evict_locked(now)
            entry = self._engines.get(tenant_id)
            if entry is not None:
                engine, _ = entry
                self._engines.move_to_end(tenant_id)
                self._engines[tenant_id] = (engine, now)
                return engine

            engine = SqliteEdgeEngine(
                db_path=str(self._path_for(tenant_id)), ranker=self.ranker
            )
            engine.initialize_schema()
            self._engines[tenant_id] = (engine, now)
            logger.info("Initialized edge engine for tenant '%s'", tenant_id)
            return engine

    def evict(self, tenant_id: str) -> None:
        with self._lock:
            self._engines.pop(tenant_id, None)

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._engines)
