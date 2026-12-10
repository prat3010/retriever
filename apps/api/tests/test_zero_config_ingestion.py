"""Unit test suite for Zero-Config Self-Adaptive Ingestion Pipeline."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.adapters.ingestion.sync_ingestion_service import ingest_file_sync


@pytest.mark.asyncio
async def test_zero_config_python_ast_ingestion() -> None:
    """Verify python code files automatically use AST chunker and get contextual prefix."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "service.py"
    code_content = (
        b"def process_data(x):\n    return x * 2\n\nclass DataHandler:\n    pass\n"
    )

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.1] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=code_content,
            file_hash="hash123",
            mime_type="text/x-python",
            embedder=embedder,
        )

        assert result.chunk_count > 0
        assert embedder.embed_batch.called
        texts_embedded = embedder.embed_batch.call_args[0][0]
        assert len(texts_embedded) == result.chunk_count
        assert all(t.startswith("[Document: service.py]\n") for t in texts_embedded)


@pytest.mark.asyncio
async def test_zero_config_markdown_ingestion() -> None:
    """Verify markdown files automatically use header-bounded chunking."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "README.md"
    md_content = (
        b"# Introduction\nWelcome to Retriever.\n\n## Features\n- Zero config RAG\n"
    )

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.2] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=md_content,
            file_hash="hash456",
            mime_type="text/markdown",
            embedder=embedder,
        )

        assert result.chunk_count >= 2
        texts_embedded = embedder.embed_batch.call_args[0][0]
        assert all(t.startswith("[Document: README.md]\n") for t in texts_embedded)


@pytest.mark.asyncio
async def test_zero_config_hierarchical_document_ingestion() -> None:
    """Verify standard document uploads use Hierarchical parent-child chunking with linked parent_chunk_id."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "company_policy.txt"
    text_content = b"Paragraph 1. " * 300  # Multi-paragraph document text

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.3] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=text_content,
            file_hash="hash789",
            mime_type="text/plain",
            embedder=embedder,
        )

        assert result.chunk_count > 0
        added_chunks = [
            call.args[0]
            for call in mock_session.add.call_args_list
            if hasattr(call.args[0], "parent_chunk_id")
        ]
        assert len(added_chunks) == result.chunk_count
        child_chunks = [c for c in added_chunks if c.parent_chunk_id is not None]
        parent_chunks = [c for c in added_chunks if c.parent_chunk_id is None]

        assert len(child_chunks) > 0
        assert len(parent_chunks) > 0
        parent_ids = {p.chunk_id for p in parent_chunks}
        assert all(c.parent_chunk_id in parent_ids for c in child_chunks)


def _create_mock_docx() -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body>
                <w:p><w:r><w:t>This is a master services agreement.</w:t></w:r></w:p>
                <w:p><w:r><w:t>Section 1: Termination clause.</w:t></w:r></w:p>
            </w:body>
        </w:document>"""
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def _create_mock_xlsx() -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        sst = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="3" uniqueCount="3">
            <si><t>Month</t></si>
            <si><t>Revenue</t></si>
            <si><t>Jan</t></si>
        </sst>"""
        z.writestr("xl/sharedStrings.xml", sst)
        sheet = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
            <sheetData>
                <row r="1">
                    <c r="A1" t="s"><v>0</v></c>
                    <c r="B1" t="s"><v>1</v></c>
                </row>
                <row r="2">
                    <c r="A2" t="s"><v>2</v></c>
                    <c r="B2"><v>10000</v></c>
                </row>
            </sheetData>
        </worksheet>"""
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_zero_config_docx_ingestion() -> None:
    """Verify Microsoft Word (.docx) files are parsed and ingested with contextual prefix."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "contract.docx"
    docx_content = _create_mock_docx()

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.15] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=docx_content,
            file_hash="hash_docx",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            embedder=embedder,
        )

        assert result.chunk_count > 0
        texts_embedded = embedder.embed_batch.call_args[0][0]
        assert any("master services agreement" in t.lower() for t in texts_embedded)
        assert all(t.startswith("[Document: contract.docx]\n") for t in texts_embedded)


@pytest.mark.asyncio
async def test_zero_config_xlsx_ingestion() -> None:
    """Verify Microsoft Excel (.xlsx) files are parsed into markdown tables and ingested."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "financial_model.xlsx"
    xlsx_content = _create_mock_xlsx()

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.25] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=xlsx_content,
            file_hash="hash_xlsx",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            embedder=embedder,
        )

        assert result.chunk_count > 0
        texts_embedded = embedder.embed_batch.call_args[0][0]
        assert any("Month" in t and "Revenue" in t for t in texts_embedded)
        assert all(
            t.startswith("[Document: financial_model.xlsx]\n") for t in texts_embedded
        )


@pytest.mark.asyncio
async def test_zero_config_markdown_with_tables_and_forms_ingestion() -> None:
    """Verify markdown containing tables or forms uses layout-aware chunker and records metadata."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "service_catalog.md"
    content = b"""# Engineering Service Catalog

Role: Principal AI Architect
Location: Remote / Global
Day Rate: $300 USD

| Engine Tier | Price INR | Price USD | Turnaround |
| --- | --- | --- | --- |
| Tier 1 Landing Page | \xe2\x82\xb930,000 | $400 | 3-5 Days |
| Tier 2 Multipage Web | \xe2\x82\xb955,000 | $750 | 1-2 Weeks |
| Tier 3 Full-Stack SaaS | \xe2\x82\xb9175,000 | $2,400 | 2-4 Weeks |
"""

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.35] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=content,
            file_hash="hash_md_table",
            mime_type="text/markdown",
            embedder=embedder,
        )

        assert result.chunk_count >= 1
        added_chunks = [
            call.args[0]
            for call in mock_session.add.call_args_list
            if hasattr(call.args[0], "meta_data")
        ]
        assert len(added_chunks) == result.chunk_count
        # Assert that layout_meta and chunker captured table or form elements
        has_table_meta = any(
            c.meta_data.get("is_table") or c.meta_data.get("element_type") == "table"
            for c in added_chunks
        )
        assert has_table_meta


@pytest.mark.asyncio
async def test_zero_config_pure_markdown_layout_aware_chunking() -> None:
    """Verify pure narrative markdown uses LayoutAwareChunker with section path breadcrumbs."""
    tenant_id = str(uuid.uuid4())
    doc_id = str(uuid.uuid4())
    filename = "pure_narrative.md"
    content = b"""# Systems Architecture
## Subsystem Alpha
This section discusses the core architectural decisions and decoupled domain boundaries.

## Subsystem Beta
This section details performance budgets and low-latency cache invalidation.
"""

    embedder = AsyncMock()
    embedder.embed_batch.side_effect = lambda texts: [[0.42] * 1536 for _ in texts]

    mock_doc = MagicMock()
    mock_doc.collection_id = None
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_doc

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.execute.return_value = mock_result

    with patch(
        "src.adapters.ingestion.sync_ingestion_service.tenant_session"
    ) as mock_tenant_session:
        mock_tenant_session.return_value.__aenter__.return_value = mock_session

        result = await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=doc_id,
            filename=filename,
            file_content=content,
            file_hash="hash_pure_md",
            mime_type="text/markdown",
            embedder=embedder,
        )

        assert result.chunk_count >= 1
        added_chunks = [
            call.args[0]
            for call in mock_session.add.call_args_list
            if hasattr(call.args[0], "meta_data")
        ]
        assert len(added_chunks) == result.chunk_count
        # Assert layout_aware strategy and section_path breadcrumbs were captured
        assert any(
            c.meta_data.get("strategy") == "layout_aware" for c in added_chunks
        )
        assert any(
            "section_path" in c.meta_data for c in added_chunks
        )


