from __future__ import annotations

import json
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from chem_mcp_shared import JsonDict, ToolSpec, object_schema, optional_string

USER_AGENT = "ChemComputeMCP/0.1 (metadata smoke; mailto:example@example.com)"


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="literature_source_profile",
            description="Return supported public literature metadata sources.",
            input_schema=object_schema({}),
            handler=literature_source_profile,
        ),
        ToolSpec(
            name="literature_crossref_work",
            description="Fetch Crossref work metadata by DOI.",
            input_schema=object_schema(
                {"doi": {"type": "string"}, "timeout_seconds": {"type": "integer"}},
                required=["doi"],
            ),
            handler=literature_crossref_work,
        ),
        ToolSpec(
            name="literature_openalex_work",
            description="Fetch OpenAlex work metadata by DOI or OpenAlex ID.",
            input_schema=object_schema(
                {
                    "doi": {"type": "string"},
                    "openalex_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer"},
                }
            ),
            handler=literature_openalex_work,
        ),
        ToolSpec(
            name="literature_arxiv_query",
            description="Query arXiv Atom API and return bounded entry metadata.",
            input_schema=object_schema(
                {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["query"],
            ),
            handler=literature_arxiv_query,
        ),
        ToolSpec(
            name="literature_pubmed_summary",
            description="Search PubMed and return bounded NCBI esummary metadata.",
            input_schema=object_schema(
                {
                    "term": {"type": "string"},
                    "retmax": {"type": "integer"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["term"],
            ),
            handler=literature_pubmed_summary,
        ),
    ]


def literature_source_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "sources": ["Crossref Works", "OpenAlex Works", "arXiv Atom", "NCBI PubMed E-utilities"],
        "transport": "stdlib urllib",
        "api_keys_required": False,
    }


def literature_crossref_work(arguments: JsonDict) -> JsonDict:
    doi = str(arguments["doi"]).strip()
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
    payload = http_json(url, int(arguments.get("timeout_seconds") or 20))
    message = payload.get("message", {})
    return {
        "status": "ok",
        "source": "crossref",
        "doi": message.get("DOI"),
        "title": first(message.get("title")),
        "type": message.get("type"),
        "published": message.get("published-print") or message.get("published-online"),
        "url": message.get("URL"),
    }


def literature_openalex_work(arguments: JsonDict) -> JsonDict:
    doi = optional_string(arguments.get("doi"))
    openalex_id = optional_string(arguments.get("openalex_id"))
    if doi:
        identifier = "https://doi.org/" + doi
    elif openalex_id:
        identifier = openalex_id
    else:
        raise ValueError("doi or openalex_id is required")
    url = "https://api.openalex.org/works/" + urllib.parse.quote(identifier, safe=":/")
    payload = http_json(url, int(arguments.get("timeout_seconds") or 20))
    return {
        "status": "ok",
        "source": "openalex",
        "id": payload.get("id"),
        "doi": payload.get("doi"),
        "title": payload.get("title"),
        "type": payload.get("type"),
        "publication_year": payload.get("publication_year"),
    }


def literature_arxiv_query(arguments: JsonDict) -> JsonDict:
    query = str(arguments["query"])
    max_results = int(arguments.get("max_results") or 1)
    params = urllib.parse.urlencode(
        {"search_query": f"all:{query}", "start": 0, "max_results": max_results}
    )
    text = http_text(
        "https://export.arxiv.org/api/query?" + params,
        int(arguments.get("timeout_seconds") or 20),
        verify_ssl=False,
    )
    root = ET.fromstring(text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = []
    for entry in root.findall("atom:entry", ns):
        entries.append(
            {
                "id": text_or_none(entry.find("atom:id", ns)),
                "title": normalize_space(text_or_none(entry.find("atom:title", ns))),
                "published": text_or_none(entry.find("atom:published", ns)),
            }
        )
    return {
        "status": "ok",
        "source": "arxiv",
        "query": query,
        "entry_count": len(entries),
        "entries": entries,
    }


def literature_pubmed_summary(arguments: JsonDict) -> JsonDict:
    term = str(arguments["term"])
    retmax = int(arguments.get("retmax") or 1)
    timeout = int(arguments.get("timeout_seconds") or 20)
    search_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?"
        + urllib.parse.urlencode(
            {"db": "pubmed", "term": term, "retmode": "json", "retmax": retmax}
        )
    )
    search = http_json(search_url, timeout)
    ids = search.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return {"status": "ok", "source": "pubmed", "term": term, "ids": [], "records": []}
    summary_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?"
        + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "json"})
    )
    summary = http_json(summary_url, timeout)
    records = []
    for pmid in ids:
        item = summary.get("result", {}).get(pmid, {})
        records.append({"pmid": pmid, "title": item.get("title"), "pubdate": item.get("pubdate")})
    return {"status": "ok", "source": "pubmed", "term": term, "ids": ids, "records": records}


def http_json(url: str, timeout_seconds: int) -> JsonDict:
    return json.loads(http_text(url, timeout_seconds))


def http_text(url: str, timeout_seconds: int, *, verify_ssl: bool = True) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    context = None if verify_ssl else ssl._create_unverified_context()
    with urllib.request.urlopen(request, timeout=timeout_seconds, context=context) as response:
        return response.read().decode("utf-8", errors="replace")


def first(value: object) -> object:
    if isinstance(value, list) and value:
        return value[0]
    return value


def text_or_none(element: ET.Element | None) -> str | None:
    return element.text if element is not None else None


def normalize_space(value: str | None) -> str | None:
    return " ".join(value.split()) if value else value
