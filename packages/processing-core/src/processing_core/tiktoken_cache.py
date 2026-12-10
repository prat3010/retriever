"""Use the bundled ``cl100k_base`` cache for tiktoken.

By default tiktoken caches downloaded BPE files in the system temp directory.
A fresh CI runner, container, or air-gapped host has no cache, so
``tiktoken.get_encoding`` downloads the file with ``urllib`` and no timeout.
When that host is unreachable the download hangs startup indefinitely.

The cache file is bundled with this package (same SHA-256 as the published
``cl100k_base.tiktoken``), so tokenization is deterministic and offline-safe.
Operators can still override ``TIKTOKEN_CACHE_DIR`` explicitly.
"""

import os
from pathlib import Path

_BUNDLED_CACHE = Path(__file__).with_name("data") / "tiktoken"


def configure_tiktoken_cache() -> None:
    """Point tiktoken at the bundled cache unless one is explicitly configured."""
    os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(_BUNDLED_CACHE))
