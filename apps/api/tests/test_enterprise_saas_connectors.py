"""Automated test suite for Turn-Key Enterprise SaaS Connectors (Milestone 125)."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.domain.abstractions.connector import (
    ConnectorConfig,
    ConnectorSyncState,
)
from src.domain.connectors.confluence_jira import (
    ConfluenceConnector,
    JiraConnector,
    _html_to_markdown,
)
from src.domain.connectors.google_drive import GoogleDriveConnector
from src.domain.connectors.microsoft365 import Microsoft365Connector
from src.domain.connectors.notion import NotionConnector
from src.domain.connectors.registry import ConnectorRegistry

# ==============================================================================
# Google Drive & Docs Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_google_drive_manifest_and_validation():
    connector = GoogleDriveConnector()
    manifest = connector.get_manifest()
    assert manifest.connector_type == "google_drive"
    assert manifest.supports_incremental is True
    assert "folder_id" in manifest.required_parameters

    # Credential validation via HTTP transport
    def handler(request: httpx.Request) -> httpx.Response:
        if "/files/root_123" in str(request.url):
            return httpx.Response(200, json={"id": "root_123", "name": "Root"})
        return httpx.Response(404)

    config_valid = ConnectorConfig(
        id="conn_gdrive_1",
        name="Corp Drive",
        connector_type="google_drive",
        configuration={"folder_id": "root_123", "access_token": "tok_test"},
    )
    with patch(
        "src.domain.connectors.google_drive.create_http_client",
        side_effect=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw),
    ):
        assert await connector.validate_credentials(config_valid) is True

    # Missing folder_id
    config_invalid = ConnectorConfig(
        id="conn_gdrive_2",
        name="Corp Drive",
        connector_type="google_drive",
        configuration={"access_token": "token_xyz"},
    )
    assert await connector.validate_credentials(config_invalid) is False


def test_google_drive_acl_parsing():
    # Anyone access -> is_public = True
    perms_public = [{"type": "anyone", "role": "reader"}]
    u, g, is_pub = GoogleDriveConnector._parse_permissions(perms_public)
    assert is_pub is True
    assert u == []

    # Restricted access with specific user and group
    perms_restricted = [
        {"type": "user", "role": "reader", "emailAddress": "alice@corp.internal"},
        {
            "type": "group",
            "role": "writer",
            "emailAddress": "security-team@corp.internal",
        },
        {"type": "domain", "role": "reader", "domain": "corp.internal"},
    ]
    u, g, is_pub = GoogleDriveConnector._parse_permissions(perms_restricted)
    assert is_pub is False
    assert "alice@corp.internal" in u
    assert "security-team@corp.internal" in g
    assert "corp.internal" in g


@pytest.mark.asyncio
async def test_google_drive_sandbox_and_incremental():
    connector = GoogleDriveConnector()
    config = ConnectorConfig(
        id="conn_gdrive_test",
        name="Google Drive",
        connector_type="google_drive",
        configuration={"folder_id": "folder_abc", "access_token": "tok_test"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if "/files?" in str(request.url) or "q=" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "files": [
                        {
                            "id": "f_pub",
                            "name": "roadmap.md",
                            "mimeType": "text/markdown",
                            "webViewLink": "https://drive.google.com/file/d/f_pub",
                            "modifiedTime": "2026-09-23T00:00:00Z",
                            "permissions": [{"type": "anyone", "role": "reader"}],
                        },
                        {
                            "id": "f_sec",
                            "name": "audit.txt",
                            "mimeType": "text/plain",
                            "webViewLink": "https://drive.google.com/file/d/f_sec",
                            "modifiedTime": "2026-09-23T01:00:00Z",
                            "permissions": [{"type": "group", "role": "reader", "emailAddress": "security-team"}],
                        },
                    ]
                },
            )
        if "/files/f_pub" in str(request.url):
            return httpx.Response(200, text="Public doc")
        if "/files/f_sec" in str(request.url):
            return httpx.Response(200, text="Secret doc")
        return httpx.Response(404)

    with patch(
        "src.domain.connectors.google_drive.create_http_client",
        side_effect=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw),
    ):
        docs = await connector.fetch_documents(config)
        assert len(docs) == 2
        assert any(d.is_public is True for d in docs)
        assert any(
            d.is_public is False and "security-team" in d.allowed_groups for d in docs
        )

        state = ConnectorSyncState()
        inc_docs, new_state = await connector.fetch_incremental(config, state)
        assert len(inc_docs) == 2
        assert new_state.cursor is not None


# ==============================================================================
# Notion Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_notion_manifest_and_table_parsing():
    connector = NotionConnector()
    manifest = connector.get_manifest()
    assert manifest.connector_type == "notion"
    assert manifest.supports_incremental is True
    assert "database_id" in manifest.required_parameters

    # Table formatting test
    table_data = {"table_width": 2, "has_column_header": True}
    mock_res = MagicMock()
    mock_res.status_code = 200
    mock_res.json.return_value = {
        "results": [
            {
                "type": "table_row",
                "table_row": {
                    "cells": [
                        [{"plain_text": "Feature"}],
                        [{"plain_text": "Status"}],
                    ]
                },
            },
            {
                "type": "table_row",
                "table_row": {
                    "cells": [
                        [{"plain_text": "Vector Search"}],
                        [{"plain_text": "Production"}],
                    ]
                },
            },
        ]
    }

    mock_client = MagicMock()
    mock_client.get = AsyncMock(return_value=mock_res)

    md_table = await connector._fetch_table_markdown(
        client=mock_client,
        table_block_id="tbl_123",
        headers={},
        table_data=table_data,
    )
    assert "| Feature | Status |" in md_table
    assert "| Vector Search | Production |" in md_table


@pytest.mark.asyncio
async def test_notion_sandbox_and_incremental():
    connector = NotionConnector()
    config = ConnectorConfig(
        id="conn_notion_test",
        name="Notion DB",
        connector_type="notion",
        configuration={"database_id": "db_notion_xyz", "api_key": "tok_notion", "default_groups": ["engineering"]},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if "/databases/db_notion_xyz/query" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "p_1",
                            "last_edited_time": "2026-09-23T00:00:00Z",
                            "url": "https://notion.so/p_1",
                            "created_by": {"id": "u_1"},
                            "properties": {"Name": {"type": "title", "title": [{"plain_text": "Onboarding"}]}},
                        },
                        {
                            "id": "p_2",
                            "last_edited_time": "2026-09-23T01:00:00Z",
                            "url": "https://notion.so/p_2",
                            "created_by": {"id": "u_2"},
                            "properties": {"Name": {"type": "title", "title": [{"plain_text": "FAQ"}]}},
                        },
                    ]
                },
            )
        if "/blocks/p_1/children" in str(request.url):
            return httpx.Response(200, json={"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "| Vector Engine |"}]}}]})
        if "/blocks/p_2/children" in str(request.url):
            return httpx.Response(200, json={"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "FAQ content"}]}}]})
        return httpx.Response(404)

    with patch(
        "src.domain.connectors.notion.create_http_client",
        side_effect=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw),
    ):
        docs = await connector.fetch_documents(config)
        assert len(docs) == 2
        assert any("| Vector Engine |" in d.content for d in docs)
        assert any("engineering" in d.allowed_groups for d in docs)

        state = ConnectorSyncState(cursor="2026-09-01T00:00:00Z")
        inc_docs, new_state = await connector.fetch_incremental(config, state)
        assert len(inc_docs) >= 1
        assert new_state.cursor is not None


# ==============================================================================
# Atlassian Confluence Tests
# ==============================================================================


def test_confluence_html_macro_conversion():
    raw_xhtml = (
        "<h1>Sprint Goals</h1>"
        '<ac:structured-macro ac:name="info">'
        "<ac:rich-text-body>Remember to tag reviewers.</ac:rich-text-body>"
        "</ac:structured-macro>"
        "<p>Please check <strong>architecture</strong> guidelines.</p>"
        "<table><tr><th>Component</th><th>Owner</th></tr><tr><td>Vector Rerank</td><td>Search Team</td></tr></table>"
        '<ac:structured-macro ac:name="code">'
        "<ac:plain-text-body><![CDATA[def search(): pass]]></ac:plain-text-body>"
        "</ac:structured-macro>"
    )
    md = _html_to_markdown(raw_xhtml)
    assert "# Sprint Goals" in md
    assert "> [!NOTE]" in md
    assert "Remember to tag reviewers." in md
    assert "**architecture**" in md
    assert "| Component | Owner |" in md
    assert "| Vector Rerank | Search Team |" in md
    assert "```\ndef search(): pass\n```" in md


@pytest.mark.asyncio
async def test_confluence_connector_sandbox_and_manifest():
    connector = ConfluenceConnector()
    manifest = connector.get_manifest()
    assert manifest.connector_type == "confluence"
    assert manifest.supports_incremental is True
    assert "space_key" in manifest.required_parameters

    config = ConnectorConfig(
        id="conn_confluence_test",
        name="Confluence Knowledge",
        connector_type="confluence",
        configuration={
            "space_key": "ENG",
            "cloud_url": "https://enterprise.atlassian.net",
            "email": "bot@company.com",
            "api_token": "tok_conf",
        },
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if "/wiki/rest/api/space/ENG" in str(request.url):
            return httpx.Response(200, json={"key": "ENG"})
        if "/wiki/rest/api/content" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "10001",
                            "title": "Microservices Architecture Blueprint",
                            "body": {"storage": {"value": "<p>Microservices Architecture Blueprint</p>"}},
                            "version": {"when": "2026-09-23T00:00:00Z"},
                            "_links": {"webui": "/spaces/ENG/pages/10001"},
                            "restrictions": {"read": {"restrictions": {"user": {"results": [{"email": "ciso@company.com"}]}, "group": {"results": []}}}},
                        },
                        {
                            "id": "10002",
                            "title": "Public Overview",
                            "body": {"storage": {"value": "<p>Overview</p>"}},
                            "version": {"when": "2026-09-23T01:00:00Z"},
                            "_links": {"webui": "/spaces/ENG/pages/10002"},
                        },
                    ]
                },
            )
        return httpx.Response(404)

    with patch(
        "src.domain.connectors.confluence_jira.create_http_client",
        side_effect=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw),
    ):
        assert await connector.validate_credentials(config) is True

        docs = await connector.fetch_documents(config)
        assert len(docs) == 2
        assert any("Microservices Architecture Blueprint" in d.content for d in docs)
        assert any("ciso@company.com" in d.allowed_users for d in docs)

        state = ConnectorSyncState()
        inc_docs, new_state = await connector.fetch_incremental(config, state)
        assert len(inc_docs) == 2
        assert new_state.cursor is not None


# ==============================================================================
# Atlassian Jira Software Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_jira_connector_sandbox_and_formatting():
    connector = JiraConnector()
    manifest = connector.get_manifest()
    assert manifest.connector_type == "jira"
    assert manifest.supports_incremental is True
    assert "project_key" in manifest.required_parameters

    config = ConnectorConfig(
        id="conn_jira_test",
        name="Jira Board",
        connector_type="jira",
        configuration={
            "project_key": "PROJ",
            "cloud_url": "https://enterprise.atlassian.net",
            "email": "bot@corp.internal",
            "api_token": "tok_jira",
        },
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if "/rest/api/3/project/PROJ" in str(request.url):
            return httpx.Response(200, json={"key": "PROJ"})
        if "/rest/api/3/search" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "issues": [
                        {
                            "key": "PROJ-101",
                            "fields": {
                                "summary": "OAuth Gateway",
                                "status": {"name": "In Progress"},
                                "issuetype": {"name": "Story"},
                                "priority": {"name": "High"},
                                "assignee": {"emailAddress": "alice@corp.internal"},
                                "reporter": {"emailAddress": "bob@corp.internal"},
                                "project": {"key": "PROJ"},
                                "updated": "2026-09-23T00:00:00Z",
                            },
                        },
                        {
                            "key": "PROJ-102",
                            "fields": {
                                "summary": "Public Docs",
                                "status": {"name": "Done"},
                                "issuetype": {"name": "Task"},
                                "priority": {"name": "Medium"},
                                "project": {"key": "PROJ"},
                                "updated": "2026-09-23T01:00:00Z",
                            },
                        },
                    ]
                },
            )
        return httpx.Response(404)

    with patch(
        "src.domain.connectors.confluence_jira.create_http_client",
        side_effect=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw),
    ):
        assert await connector.validate_credentials(config) is True

        docs = await connector.fetch_documents(config)
        assert len(docs) == 2
        assert any("[PROJ-101]" in d.content for d in docs)
        assert any("alice@corp.internal" in d.allowed_users for d in docs)
        assert any("jira-project-proj" in d.allowed_groups for d in docs)

    # Test issue formatting helper directly
    mock_issue = {
        "key": "DEV-42",
        "fields": {
            "summary": "Fix connection pooling latency",
            "status": {"name": "In Progress"},
            "issuetype": {"name": "Bug"},
            "priority": {"name": "High"},
            "assignee": {
                "emailAddress": "dev@corp.internal",
                "displayName": "Dev User",
            },
            "reporter": {"emailAddress": "qa@corp.internal", "displayName": "QA User"},
            "created": "2026-09-20",
            "updated": "2026-09-22",
            "description": "Connection exhaustion observed on replica 3.",
            "project": {"key": "DEV"},
            "security": {"name": "Confidential Security"},
            "comment": {
                "comments": [
                    {
                        "author": {"displayName": "Dev User"},
                        "created": "2026-09-21",
                        "body": "Pushed pool size bump to 50.",
                    }
                ]
            },
        },
    }
    md, users, groups, is_pub = JiraConnector._format_issue_markdown(
        mock_issue, "https://jira.corp.internal"
    )
    assert "[DEV-42] Fix connection pooling latency" in md
    assert "dev@corp.internal" in users
    assert "qa@corp.internal" in users
    assert "jira-project-dev" in groups
    assert "jira-security-confidential-security" in groups
    assert is_pub is False


# ==============================================================================
# Microsoft 365 (SharePoint & OneDrive) Tests
# ==============================================================================


def test_microsoft_graph_acl_parsing():
    # Anonymous link -> is_public = True
    perms_link = [{"link": {"scope": "anonymous"}}]
    u, g, is_pub = Microsoft365Connector._parse_graph_permissions(perms_link)
    assert is_pub is True

    # Granted identities with Azure AD users and groups
    perms_identities = [
        {
            "grantedToV2": {
                "user": {"userPrincipalName": "executive@enterprise.onmicrosoft.com"},
                "group": {"displayName": "Board-Auditors"},
            }
        },
        {
            "grantedToIdentitiesV2": [
                {"group": {"displayName": "Security-Admins"}},
                {"user": {"email": "analyst@enterprise.onmicrosoft.com"}},
            ]
        },
        {"link": {"scope": "organization"}},
    ]
    u, g, is_pub = Microsoft365Connector._parse_graph_permissions(perms_identities)
    assert is_pub is False
    assert "executive@enterprise.onmicrosoft.com" in u
    assert "analyst@enterprise.onmicrosoft.com" in u
    assert "Board-Auditors" in g
    assert "Security-Admins" in g
    assert "organization-members" in g


@pytest.mark.asyncio
async def test_microsoft365_sandbox_and_manifest():
    connector = Microsoft365Connector()
    manifest = connector.get_manifest()
    assert manifest.connector_type == "microsoft365"
    assert manifest.supports_incremental is True
    assert "drive_id" in manifest.required_parameters

    config = ConnectorConfig(
        id="conn_m365_test",
        name="SharePoint Corp Library",
        connector_type="microsoft365",
        configuration={"drive_id": "drive_root_001", "access_token": "tok_m365"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/drives/drive_root_001"):
            return httpx.Response(200, json={"id": "drive_root_001"})
        if "/root/children" in url or "/root/delta" in url:
            return httpx.Response(
                200,
                json={
                    "@odata.deltaLink": "https://graph.microsoft.com/v1.0/drives/drive_root_001/root/delta?token=next",
                    "value": [
                        {
                            "id": "item_1",
                            "name": "governance.md",
                            "webUrl": "https://sharepoint.com/gov",
                            "lastModifiedDateTime": "2026-09-23T00:00:00Z",
                            "file": {"mimeType": "text/markdown"},
                            "permissions": [{"link": {"scope": "organization"}}],
                        },
                        {
                            "id": "item_2",
                            "name": "mna.txt",
                            "webUrl": "https://sharepoint.com/mna",
                            "lastModifiedDateTime": "2026-09-23T01:00:00Z",
                            "file": {"mimeType": "text/plain"},
                            "permissions": [{"grantedToV2": {"group": {"displayName": "executive-leadership"}}}],
                        },
                    ],
                },
            )
        if "/items/item_1/content" in url:
            return httpx.Response(200, text="# Enterprise Cloud Governance Policy")
        if "/items/item_2/content" in url:
            return httpx.Response(200, text="Executive M&A Briefing")
        return httpx.Response(404)

    with patch(
        "src.domain.connectors.microsoft365.create_http_client",
        side_effect=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(handler), **kw),
    ):
        assert await connector.validate_credentials(config) is True

        docs = await connector.fetch_documents(config)
        assert len(docs) == 2
        assert any("Enterprise Cloud Governance Policy" in d.content for d in docs)
        assert any("organization-members" in d.allowed_groups for d in docs)
        assert any("executive-leadership" in d.allowed_groups for d in docs)

        state = ConnectorSyncState()
        inc_docs, new_state = await connector.fetch_incremental(config, state)
        assert len(inc_docs) == 2
        assert new_state.cursor is not None


# ==============================================================================
# Connector Registry Catalog Tests
# ==============================================================================


def test_connector_registry_catalog():
    manifests = ConnectorRegistry.list_manifests()
    types = {m.connector_type for m in manifests}

    assert "google_drive" in types
    assert "notion" in types
    assert "confluence" in types
    assert "jira" in types
    assert "microsoft365" in types

    # Check resolution
    assert isinstance(
        ConnectorRegistry.get_connector("confluence"), ConfluenceConnector
    )
    assert isinstance(ConnectorRegistry.get_connector("jira"), JiraConnector)
    assert isinstance(
        ConnectorRegistry.get_connector("microsoft365"), Microsoft365Connector
    )
    assert isinstance(
        ConnectorRegistry.get_connector("sharepoint"), Microsoft365Connector
    )
    assert isinstance(
        ConnectorRegistry.get_connector("google_drive"), GoogleDriveConnector
    )
    assert isinstance(ConnectorRegistry.get_connector("notion"), NotionConnector)


def test_hexagonal_architecture_enterprise_connectors():
    """Ensure connector domain implementations have zero forbidden framework or adapter imports."""
    import ast
    import os

    target_files = [
        "apps/api/src/domain/connectors/google_drive.py",
        "apps/api/src/domain/connectors/notion.py",
        "apps/api/src/domain/connectors/confluence_jira.py",
        "apps/api/src/domain/connectors/microsoft365.py",
    ]

    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../"))
    forbidden_prefixes = ("src.adapters", "src.routers", "sqlalchemy", "fastapi")

    for rel_path in target_files:
        full_path = os.path.join(base_dir, rel_path)
        with open(full_path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=full_path)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for forbidden in forbidden_prefixes:
                        assert not alias.name.startswith(forbidden), (
                            f"Forbidden import '{alias.name}' in {rel_path}"
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                for forbidden in forbidden_prefixes:
                    assert not node.module.startswith(forbidden), (
                        f"Forbidden import '{node.module}' in {rel_path}"
                    )
