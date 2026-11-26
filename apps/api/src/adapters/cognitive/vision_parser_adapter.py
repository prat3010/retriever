"""Cognitive infrastructure adapter for schematic visual ingestion and diagram parsing."""

import base64
import logging
import os
import struct

import httpx

from src.domain.abstractions.graph import EntityTriple
from src.domain.abstractions.vision import (
    BaseSchematicExtractor,
    SchematicDiagram,
    UnsupportedVisionFormatError,
    VisionServiceUnavailableError,
)
from src.domain.vision.schematic_extractor import DomainSchematicExtractor

logger = logging.getLogger(__name__)

TEXT_SCHEMATIC_EXTENSIONS = (".svg", ".json", ".mmd", ".mermaid", ".txt", ".md")
RASTER_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
RASTER_IMAGE_MIMES = {"image/png", "image/jpeg", "image/jpg", "image/webp"}


class VisionParserAdapter(BaseSchematicExtractor):
    """Adapter bridging raw binary images, SVGs, and diagram documents to domain schematic models."""

    def __init__(self, extractor: DomainSchematicExtractor | None = None) -> None:
        self.extractor = extractor or DomainSchematicExtractor()

    def _probe_image_dimensions(
        self, file_content: bytes, mime_type: str
    ) -> tuple[float, float]:
        """Extract intrinsic pixel dimensions from raw image binary headers."""
        if len(file_content) < 24:
            return 1920.0, 1080.0

        try:
            # 1. PNG Header (IHDR chunk at offset 16)
            if (
                file_content.startswith(b"\x89PNG\r\n\x1a\n")
                and len(file_content) >= 24
            ):
                w, h = struct.unpack(">II", file_content[16:24])
                if w > 0 and h > 0:
                    return float(w), float(h)

            # 2. GIF Header
            if (
                file_content.startswith((b"GIF87a", b"GIF89a"))
                and len(file_content) >= 10
            ):
                w, h = struct.unpack("<HH", file_content[6:10])
                if w > 0 and h > 0:
                    return float(w), float(h)

            # 3. JPEG SOF markers
            if file_content.startswith(b"\xff\xd8"):
                idx = 2
                length = len(file_content)
                while idx < length - 8:
                    (marker,) = struct.unpack(">H", file_content[idx : idx + 2])
                    idx += 2
                    if marker in {0xFFC0, 0xFFC2}:  # Baseline / Progressive SOF
                        (seg_len,) = struct.unpack(">H", file_content[idx : idx + 2])
                        h, w = struct.unpack(">HH", file_content[idx + 3 : idx + 7])
                        if w > 0 and h > 0:
                            return float(w), float(h)
                    elif 0xFFD0 <= marker <= 0xFFD9 or marker == 0xFF01:
                        pass
                    else:
                        (seg_len,) = struct.unpack(">H", file_content[idx : idx + 2])
                        idx += seg_len
        except Exception as exc:
            logger.debug(
                f"Binary image dimension probe fallback to default canvas: {exc}"
            )

        return 1920.0, 1080.0

    async def _extract_raster_via_vision_llm(
        self, file_content: bytes, mime_type: str
    ) -> str:
        """Call configured Multimodal Vision LLM (OpenAI/Gemini) to describe schematic flows."""
        openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not openai_key and not gemini_key:
            raise VisionServiceUnavailableError(
                "Raster image schematic extraction requires OPENAI_API_KEY or GEMINI_API_KEY."
            )

        b64 = base64.b64encode(file_content).decode("ascii")
        prompt = (
            "Extract the architecture components and directed connections from this diagram. "
            "Output lines in the format: [Source Component] -->|Protocol| [Target Component]"
        )

        if openai_key:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                                    },
                                ],
                            }
                        ],
                        "max_tokens": 800,
                    },
                )
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": prompt},
                                {"inline_data": {"mime_type": mime_type, "data": b64}},
                            ]
                        }
                    ]
                },
            )
            resp.raise_for_status()
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

    async def extract_schematic(
        self,
        file_content: bytes,
        filename: str,
        mime_type: str = "image/png",
    ) -> SchematicDiagram:
        """Extract structured schematic blueprint from SVG/text formats or Vision LLM for raster images."""
        lower_name = filename.lower()
        lower_mime = (mime_type or "").lower()

        is_text_format = (
            lower_name.endswith(TEXT_SCHEMATIC_EXTENSIONS)
            or "svg" in lower_mime
            or lower_mime.startswith("text/")
            or lower_mime == "application/json"
            or file_content.strip().startswith(b"<svg")
        )
        if is_text_format:
            try:
                return await self.extractor.extract_schematic(
                    file_content, filename, mime_type
                )
            except UnicodeDecodeError as exc:
                raise UnsupportedVisionFormatError(
                    f"File '{filename}' is not valid UTF-8 text."
                ) from exc

        is_raster = (
            lower_name.endswith(RASTER_IMAGE_EXTENSIONS)
            or lower_mime in RASTER_IMAGE_MIMES
            or file_content.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8", b"RIFF"))
        )
        if not is_raster:
            raise UnsupportedVisionFormatError(
                f"Unsupported schematic format '{mime_type}' for file '{filename}'."
            )

        vision_text = await self._extract_raster_via_vision_llm(file_content, mime_type)
        diagram = await self.extractor.extract_schematic(
            vision_text.encode("utf-8"), f"{filename}.txt", "text/plain"
        )
        diagram.filename = filename
        w, h = self._probe_image_dimensions(file_content, mime_type)
        diagram.width = w
        diagram.height = h
        return diagram

    def extract_triples_from_diagram(
        self,
        diagram: SchematicDiagram,
        tenant_id: str,
        document_id: str | None = None,
    ) -> list[EntityTriple]:
        """Delegate triple extraction to domain engine."""
        return self.extractor.extract_triples_from_diagram(
            diagram, tenant_id, document_id
        )
