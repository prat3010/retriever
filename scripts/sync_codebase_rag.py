#!/usr/bin/env python3
"""Index public documentation and system codebase into the Retriever RAG engine.

Dry run by default: it chunks every file, prints the counts, and writes
nothing. Pass ``--apply --tenant-id <uuid>`` to persist through the same
``ingest_file_sync`` engine used by uploads. Re-running ``--apply`` updates the
same deterministic documents instead of creating duplicates.
"""

import argparse
import asyncio
import hashlib
import sys
import uuid
from pathlib import Path

# Add apps/api to sys.path
api_root = Path(__file__).resolve().parent.parent / "apps" / "api"
sys.path.insert(0, str(api_root))

from src.adapters.cognitive.ast_code_chunker import AstCodeChunker  # noqa: E402
from src.domain.ingestion.ragignore import RagIgnoreFilter  # noqa: E402

PUBLIC_DOC_FILES = [
    "README.md",
    "docs/architecture.md",
    "docs/cognitive/hybrid_search_and_fusion.md",
    "docs/cognitive/agentic_workflows_and_repl.md",
    "docs/benchmarks/EMPIRICAL_LOAD_BENCHMARK_REPORT.md",
]

MIME_TYPES = {
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".py": "text/x-python",
    ".pyw": "text/x-python",
    ".ts": "text/typescript",
    ".tsx": "text/typescript",
    ".js": "text/javascript",
    ".json": "application/json",
    ".yml": "text/yaml",
    ".yaml": "text/yaml",
}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _collect_files(
    target: str, workspace_dir: Path, docs_dir: Path | None
) -> tuple[list[Path], Path]:
    base_docs = docs_dir or workspace_dir
    ignore_filter = RagIgnoreFilter(root_dir=base_docs)

    if target == "public_docs":
        files = [
            base_docs / rel_file
            for rel_file in PUBLIC_DOC_FILES
            if (base_docs / rel_file).is_file()
            and not ignore_filter.is_ignored(base_docs / rel_file)
        ]
        return files, base_docs

    ignore_filter = RagIgnoreFilter(root_dir=workspace_dir)
    files = [
        p
        for p in (workspace_dir / "apps" / "api" / "src").rglob("*.py")
        if not ignore_filter.is_ignored(p)
    ]
    return sorted(files), workspace_dir


def _chunk_count(target: str, path: Path, chunker: AstCodeChunker) -> int:
    content = path.read_text(encoding="utf-8")
    if target == "public_docs":
        return len(chunker.chunk_markdown(content, filename=path.name))
    return len(chunker.chunk_python_ast(content, filename=path.name))


async def process_ingestion(
    target: str,
    tenant_id: str | None = None,
    docs_dir: Path | None = None,
    *,
    apply: bool = False,
    embedder=None,
    document_repo=None,
    ingest_fn=None,
) -> dict[str, int]:
    """Chunk and optionally persist one catalog.

    Returns counters: discovered, chunks, created, updated, skipped, failed.
    Dry runs return created=updated=0 and never instantiate the container.
    """
    workspace_dir = Path(__file__).resolve().parent.parent
    files, base_dir = _collect_files(target, workspace_dir, docs_dir)
    chunker = AstCodeChunker()

    stats = {
        "discovered": len(files),
        "chunks": 0,
        "created": 0,
        "updated": 0,
        "skipped": 0,
        "failed": 0,
    }

    print(f"🔍 Target: {target}")
    print(f"   Tenant: {tenant_id or '<not set (dry run)>'}")
    print(f"   Root:   {base_dir}")

    chunk_counts = {path: _chunk_count(target, path, chunker) for path in files}
    stats["chunks"] = sum(chunk_counts.values())

    if not apply:
        for path, count in chunk_counts.items():
            rel = path.relative_to(base_dir)
            print(f"   • {rel} → {count} chunks")
        print(
            f"\nDry run: {stats['discovered']} file(s), {stats['chunks']} chunk(s). "
            "No writes performed."
        )
        return stats

    if not tenant_id:
        raise ValueError("tenant_id is required when apply=True")

    if ingest_fn is None:
        from src.adapters.ingestion.sync_ingestion_service import ingest_file_sync

        ingest_fn = ingest_file_sync

    if document_repo is None or embedder is None:
        from src.container import container

        document_repo = document_repo or container.document_repository
        embedder = embedder or container.search_service.embedder

    try:
        for path in files:
            rel = path.relative_to(base_dir).as_posix()
            payload = path.read_bytes()
            digest = file_sha256(path)
            document_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"retriever:rag-sync:{tenant_id}:{target}:{rel}",
                )
            )

            existing = await document_repo.get_document(tenant_id, document_id)
            if existing is not None and existing.file_hash == digest:
                stats["skipped"] += 1
                print(f"   = {rel} → unchanged ({document_id})")
                continue

            try:
                result = await ingest_fn(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    filename=rel,
                    file_content=payload,
                    file_hash=digest,
                    mime_type=MIME_TYPES.get(path.suffix.lower()),
                    embedder=embedder,
                    tags=["rag_sync", target],
                )
            except Exception as exc:  # one bad file must not hide the rest
                stats["failed"] += 1
                print(f"   ✗ {rel} → FAILED: {exc}", file=sys.stderr)
                continue

            if existing is None:
                stats["created"] += 1
                print(f"   + {rel} → created {result.document_id}")
            else:
                stats["updated"] += 1
                print(f"   ↻ {rel} → updated {result.document_id}")
    finally:
        client = getattr(embedder, "client", None)
        if client is not None and hasattr(client, "aclose"):
            await client.aclose()

    print(
        f"\nApplied: {stats['created']} created, {stats['updated']} updated, "
        f"{stats['skipped']} skipped, {stats['failed']} failed "
        f"({stats['chunks']} chunks across {stats['discovered']} file(s))."
    )
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retriever Codebase & Docs RAG Sync Tool (dry run by default)"
    )
    parser.add_argument(
        "--target",
        choices=["public_docs", "internal_codebase"],
        default="public_docs",
        help="Target indexing catalog",
    )
    parser.add_argument(
        "--docs-dir",
        default=None,
        help="Custom root directory containing documentation to index (defaults to repository root)",
    )
    parser.add_argument(
        "--tenant-id",
        default=None,
        help="Tenant UUID that owns the indexed documents (required with --apply)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist documents, chunks, and vectors. Without this flag the sync is a dry run.",
    )
    args = parser.parse_args()

    if args.apply and not args.tenant_id:
        parser.error("--tenant-id is required with --apply")

    stats = asyncio.run(
        process_ingestion(
            args.target,
            tenant_id=args.tenant_id,
            docs_dir=Path(args.docs_dir) if args.docs_dir else None,
            apply=args.apply,
        )
    )
    if stats["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
