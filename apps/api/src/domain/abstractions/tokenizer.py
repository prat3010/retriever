"""Pure-domain tokenizer and late-interaction model loader ports.

Allows domain chunkers, prompt builders, and ColBERT scoring logic to remain free
of direct external SDK imports (``tiktoken``, ``fastembed``) while delegating to
concrete infrastructure adapters registered via ``src.adapters``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Protocol


class TokenizerProtocol(Protocol):
    """Minimal tokenizer interface matching encode/decode operations."""

    def encode(self, text: str) -> list[int]: ...

    def decode(self, tokens: list[int]) -> str: ...


TokenizerFactory = Callable[[str], TokenizerProtocol]
ColbertModelLoader = Callable[[str], Any]

_TOKEN_CHUNK_RE = re.compile(r"\S+\s*|\s+")


class _FallbackByteTokenizer:
    """Lossless pure-Python fallback tokenizer when no external adapter is registered."""

    def encode(self, text: str) -> list[int]:
        if not text:
            return []
        tokens: list[int] = []
        for piece in _TOKEN_CHUNK_RE.findall(text):
            # Pack short pieces or fall back to raw UTF-8 codepoint sequence so
            # both length estimation (~words/whitespace) and exact decode work.
            data = piece.encode("utf-8")
            if len(data) <= 4:
                val = int.from_bytes(data, "big")
                tokens.append((len(data) << 32) | val)
            else:
                for b in data:
                    tokens.append((1 << 32) | b)
        return tokens

    def decode(self, tokens: list[int]) -> str:
        buf = bytearray()
        for tok in tokens:
            length = tok >> 32
            val = tok & 0xFFFFFFFF
            buf.extend(val.to_bytes(max(1, length), "big"))
        return buf.decode("utf-8", errors="replace")


_fallback_tokenizer = _FallbackByteTokenizer()
_tokenizer_factory: TokenizerFactory | None = None
_colbert_model_loader: ColbertModelLoader | None = None


def register_tokenizer_factory(factory: TokenizerFactory) -> None:
    """Register the infrastructure tokenizer factory (e.g. tiktoken adapter)."""
    global _tokenizer_factory
    _tokenizer_factory = factory


def get_tokenizer(encoding_name: str = "cl100k_base") -> TokenizerProtocol:
    """Resolve the registered tokenizer adapter, falling back to pure Python."""
    if _tokenizer_factory is not None:
        return _tokenizer_factory(encoding_name)
    return _fallback_tokenizer


def register_colbert_model_loader(loader: ColbertModelLoader) -> None:
    """Register the infrastructure ColBERT ONNX model loader."""
    global _colbert_model_loader
    _colbert_model_loader = loader


def load_colbert_model(model_name: str) -> Any | None:
    """Load an ONNX ColBERT model via the registered adapter, or return None."""
    if _colbert_model_loader is None:
        return None
    return _colbert_model_loader(model_name)
