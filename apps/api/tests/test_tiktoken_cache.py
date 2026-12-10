"""The tokenizer must load from the bundled cache, never from the network."""

import hashlib
import os
from pathlib import Path

from processing_core.tiktoken_cache import configure_tiktoken_cache

_CL100K_BLOB = (
    "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
)
_CL100K_SHA256 = "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"


def test_bundled_tiktoken_cache_is_complete():
    configure_tiktoken_cache()
    cache_dir = Path(os.environ["TIKTOKEN_CACHE_DIR"])
    cache_file = cache_dir / hashlib.sha1(_CL100K_BLOB.encode()).hexdigest()

    assert cache_file.is_file(), f"missing bundled tiktoken cache at {cache_file}"
    assert hashlib.sha256(cache_file.read_bytes()).hexdigest() == _CL100K_SHA256


def test_chunker_uses_bundled_encoding():
    from processing_core import chunk_text, tokenize_text

    assert tokenize_text("hello world")
    chunks = chunk_text("hello world", chunk_size=2, chunk_overlap=0)

    assert chunks
    assert chunks[0]["content"]
