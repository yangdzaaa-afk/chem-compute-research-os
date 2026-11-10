from __future__ import annotations

import ssl
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[3]
ATOM_XML = b"""<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>https://arxiv.org/abs/2601.12345</id>
    <title>  Verified   metadata transport  </title>
    <published>2026-01-01T00:00:00Z</published>
  </entry>
</feed>"""


class _MockResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> _MockResponse:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def _invoke_arxiv(monkeypatch: pytest.MonkeyPatch, urlopen):
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "mcp"))
    from tools.mcp import chem_mcp_server

    literature_source = chem_mcp_server.load_server_module("literature-source")
    tools = {tool.name: tool for tool in literature_source.tools()}
    monkeypatch.setattr(literature_source.urllib.request, "urlopen", urlopen)
    outcome = chem_mcp_server.invoke_mcp_tool(
        "literature-source",
        "literature_arxiv_query",
        tools,
        {"query": "water", "max_results": 2, "timeout_seconds": 7},
    )
    return chem_mcp_server, outcome


def test_arxiv_handler_uses_verified_tls_and_parses_atom_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_urlopen(request, *, timeout: int, context: ssl.SSLContext):
        captured.update(request=request, timeout=timeout, context=context)
        return _MockResponse(ATOM_XML)

    _, outcome = _invoke_arxiv(monkeypatch, fake_urlopen)

    assert outcome["call_status"] == "ok"
    payload = outcome["payload"]
    assert payload["status"] == "ok"
    assert payload["source"] == "arxiv"
    assert payload["entry_count"] == 1
    assert payload["entries"] == [
        {
            "id": "https://arxiv.org/abs/2601.12345",
            "title": "Verified metadata transport",
            "published": "2026-01-01T00:00:00Z",
        }
    ]

    request = captured["request"]
    assert urlsplit(request.full_url).scheme == "https"
    assert urlsplit(request.full_url).hostname == "export.arxiv.org"
    assert parse_qs(urlsplit(request.full_url).query) == {
        "search_query": ["all:water"],
        "start": ["0"],
        "max_results": ["2"],
    }
    assert request.get_header("User-agent") == (
        "ChemComputeMCP/0.1 (metadata smoke; mailto:example@example.com)"
    )
    assert captured["timeout"] == 7
    context = captured["context"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


def test_arxiv_tls_failure_becomes_mcp_error_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fail_tls(request, *, timeout: int, context: ssl.SSLContext):
        captured.update(request=request, timeout=timeout, context=context)
        raise ssl.SSLCertVerificationError("certificate verify failed")

    chem_mcp_server, outcome = _invoke_arxiv(monkeypatch, fail_tls)
    envelope = chem_mcp_server.mcp_invocation_envelope(
        outcome,
        server="literature-source",
        requested_server="literature-source",
    )

    assert outcome["handler_executed"] is True
    assert outcome["call_status"] == "error"
    assert outcome["result_status"] == "failed"
    assert outcome["payload"] is None
    assert envelope["status"] == "error"
    assert envelope["result"] is None
    context = captured["context"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
