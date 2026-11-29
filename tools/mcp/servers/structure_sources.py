"""Structure source provider catalog and public capability descriptions."""

from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import urllib.request
from pathlib import Path

from chem_mcp_shared import JsonDict, local_command_path

from servers.structure_io import MAIN_PYTHON
from servers.structure_values import _optional_string

SOURCE_METADATA_EVIDENCE_CEILING = "source_metadata_only"


LIVE_SOURCE_MAX_BYTES = 2_000_000


LIVE_SOURCE_USER_AGENT = "ChemCompute-MCP-live-provider/0.1"


STRUCTURE_PROVIDER_CATALOG: list[JsonDict] = [
    {
        "provider_id": "provider.materials-project",
        "name": "Materials Project",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval"],
        "official_reference": "https://docs.materialsproject.org/",
        "auth_requirement": {
            "scheme": "api_key",
            "required": True,
            "secret_env_vars": ["CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY"],
        },
        "source_url_template": "https://materialsproject.org/materials/{record_id}/",
        "live_url_template": "mp_api://materials/summary/{record_id}",
        "license_note": "Check Materials Project API terms before production use.",
        "adapter_status": "live_sdk_requires_secret",
    },
    {
        "provider_id": "provider.optimade-index",
        "name": "OPTIMADE Provider Index",
        "kind": "provider_directory",
        "capabilities": ["structure_provider_discovery"],
        "official_reference": "https://www.optimade.org/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://providers.optimade.org/providers.json",
        "live_url_template": "https://providers.optimade.org/v1/links",
        "license_note": "Check OPTIMADE provider index terms and cache policy.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.cod",
        "name": "Crystallography Open Database",
        "kind": "structure_database",
        "capabilities": ["crystal_structure_search", "cif_retrieval"],
        "official_reference": "https://www.crystallography.net/cod/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://www.crystallography.net/cod/{record_slug}.cif",
        "live_url_template": "https://www.crystallography.net/cod/{record_slug}.cif",
        "license_note": "Check COD license, citation, and redistribution terms.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.oqmd",
        "name": "Open Quantum Materials Database",
        "kind": "structure_database",
        "capabilities": ["structure_search", "phase_reference_metadata"],
        "official_reference": "https://oqmd.org/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://oqmd.org/materials/entry/{record_id}",
        "live_url_template": "https://oqmd.org/oqmdapi/formationenergy?limit=1",
        "license_note": "Check OQMD terms and citation requirements.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.jarvis",
        "name": "JARVIS-DFT",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval", "cif_retrieval"],
        "official_reference": "https://jarvis.nist.gov/",
        "auth_requirement": {
            "scheme": "none",
            "required": False,
            "secret_env_vars": [],
        },
        # The record page and its public CIF route are stable for the
        # JVASP identifiers used by JARVIS.  The OPTIMADE collection endpoint
        # does not provide a reliable single-record response for these IDs.
        "source_url_template": "https://www.ctcms.nist.gov/~knc6/jsmol/{record_id}.html",
        "live_url_template": (
            "https://www.ctcms.nist.gov/~knc6/jsmol/VASP-FIGS/{record_id}/{record_id}_prem.cif"
        ),
        "license_note": "Check JARVIS/NIST terms and polite usage guidance.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.nomad",
        "name": "NOMAD",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval"],
        "official_reference": "https://nomad-lab.eu/prod/v1/docs/",
        "auth_requirement": {
            "scheme": "optional_bearer_token",
            "required": False,
            "secret_env_vars": ["CHEM_COMPUTE_NOMAD_ACCESS_TOKEN"],
        },
        "source_url_template": "https://nomad-lab.eu/prod/v1/gui/search/entries/entry/id/{record_id}",
        # NOMAD's systems endpoint returns a structure file only when the
        # requested format is explicit.  Keep the URL record-specific so the
        # saved artifact can be handed directly to the local structure tools.
        "live_url_template": "https://nomad-lab.eu/prod/v1/api/v1/systems/{record_id}?format=cif",
        "license_note": "Public entries may need no token; private access needs authorization.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.aflow",
        "name": "AFLOW",
        "kind": "structure_database",
        "capabilities": ["materials_search", "property_reference_metadata"],
        "official_reference": "https://aflowlib.org/API/aflux/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://aflowlib.org/material/?id={record_id}",
        "live_url_template": "https://aflow.org/API/aflux/?paging(1)",
        "license_note": "Check AFLOW API, citation, and redistribution terms.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.c2db",
        "name": "Computational 2D Materials Database",
        "kind": "structure_database",
        "capabilities": ["two_dimensional_materials_search"],
        "official_reference": "https://cmr.fysik.dtu.dk/c2db/c2db.html",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://cmr.fysik.dtu.dk/c2db/row/{record_id}",
        "live_url_template": "https://cmr.fysik.dtu.dk/c2db/c2db.html",
        "license_note": "Check C2DB download terms before production ingestion.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.pubchem",
        "name": "PubChem",
        "kind": "molecule_database",
        "capabilities": ["molecule_search", "structure_retrieval"],
        "official_reference": "https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://pubchem.ncbi.nlm.nih.gov/compound/{record_id}",
        "live_url_template": "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{record_id}/record/JSON?record_type=3d",
        "license_note": "Check NCBI/PubChem usage policy before production ingestion.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.rcsb-pdb",
        "name": "RCSB PDB",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval"],
        "official_reference": "https://data.rcsb.org/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://www.rcsb.org/structure/{record_id}",
        "live_url_template": "https://data.rcsb.org/rest/v1/core/entry/{record_id}",
        "license_note": "Check RCSB PDB usage and citation policy before production ingestion.",
        "adapter_status": "metadata_only",
    },
]


def structure_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "commands": {
            "atomsk": local_command_path("atomsk"),
            "packmol": local_command_path("packmol"),
            "ase": str(Path(MAIN_PYTHON).with_name("Scripts") / "ase.exe"),
        },
        "capabilities": [
            "ASE/pymatgen structure read-write",
            "ASE bulk fixture generation",
            "atomsk wrapper",
            "packmol wrapper",
            "structure provider catalog dry-run",
            "structure source record fixture replay",
            "adsorption preflight checks",
            "batch adsorption preflight checks",
        ],
    }


def structure_provider_catalog(_arguments: JsonDict) -> JsonDict:
    providers = [_provider_catalog_public_row(provider) for provider in STRUCTURE_PROVIDER_CATALOG]
    return {
        "status": "ok",
        "provider_count": len(providers),
        "providers": providers,
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
        "qualification_boundary": (
            "provider metadata supports source resolution only; ResearchDecisionPackage, "
            "canonical structure, conversion receipt, and domain gates remain required"
        ),
        "secret_values_exposed": False,
    }


def _provider_for_id(provider_id: str) -> JsonDict:
    for provider in STRUCTURE_PROVIDER_CATALOG:
        if provider["provider_id"] == provider_id:
            return provider
    supported = [provider["provider_id"] for provider in STRUCTURE_PROVIDER_CATALOG]
    raise ValueError(f"unsupported structure provider {provider_id!r}; supported={supported}")


def _provider_catalog_public_row(provider: JsonDict) -> JsonDict:
    available, missing_required = _provider_secret_status(provider)
    return {
        "provider_id": provider["provider_id"],
        "name": provider["name"],
        "kind": provider["kind"],
        "capabilities": list(provider["capabilities"]),
        "official_reference": provider["official_reference"],
        "auth_requirement": provider["auth_requirement"],
        "available_secret_env_vars": available,
        "missing_required_secret_env_vars": missing_required,
        "license_note": provider["license_note"],
        "adapter_status": provider["adapter_status"],
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
        "secret_values_exposed": False,
    }


def _provider_secret_status(provider: JsonDict) -> tuple[list[str], list[str]]:
    auth = provider["auth_requirement"]
    secret_env_vars = [str(name) for name in auth.get("secret_env_vars") or []]
    available = [name for name in secret_env_vars if os.environ.get(name)]
    if auth.get("required"):
        missing_required = [name for name in secret_env_vars if name not in available]
    else:
        missing_required = []
    return available, missing_required


def _required_secret_env_vars(provider: JsonDict) -> list[str]:
    auth = provider["auth_requirement"]
    if not auth.get("required"):
        return []
    return [str(name) for name in auth.get("secret_env_vars") or []]


def _source_quality_boundary() -> JsonDict:
    return {
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
        "cannot_replace": [
            "ResearchDecisionPackage",
            "CanonicalStructure",
            "ConversionReceipt",
            "StructureQualityGate",
            "engine_preflight",
            "claim_release_evidence",
        ],
        "allowed_use": [
            "source candidate routing",
            "fixture replay validation",
            "source artifact reference preparation",
        ],
    }


def _resolve_live_source_record(
    provider: JsonDict, record_id: str | None, *, timeout_seconds: int
) -> JsonDict:
    provider_id = str(provider["provider_id"])
    if str(provider.get("adapter_status") or "") == "metadata_only":
        return {
            "status": "blocked",
            "retrieval_status": "blocked_metadata_only_provider",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider),
        }
    if provider_id == "provider.materials-project":
        return _resolve_materials_project_live(provider, record_id, timeout_seconds=timeout_seconds)
    if provider_id == "provider.jarvis":
        return _resolve_jarvis_live(provider, record_id, timeout_seconds=timeout_seconds)
    url = _live_url(provider, record_id)
    if not url:
        return {
            "status": "blocked",
            "retrieval_status": "blocked_no_live_adapter",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider),
        }
    headers = _live_headers(provider)
    fetch = (
        _fetch_live_source(url, timeout_seconds, headers=headers)
        if headers
        else _fetch_live_source(url, timeout_seconds)
    )
    return _live_result_from_fetch(
        fetch,
        url=url,
        adapter=str(fetch.get("adapter") or "http"),
        provider=provider,
        expected_record_id=record_id,
    )


def _resolve_jarvis_live(
    provider: JsonDict, record_id: str | None, *, timeout_seconds: int
) -> JsonDict:
    normalized_record_id = _jarvis_record_id(record_id)
    if normalized_record_id is None:
        return {
            "status": "blocked",
            "retrieval_status": "blocked_invalid_record_id",
            "raw_hash": None,
            "raw_content": None,
            "content_format": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider) | {"url": None},
        }
    url = _jarvis_cif_url(normalized_record_id)
    fetch = _fetch_live_source(url, timeout_seconds)
    return _live_result_from_fetch(
        fetch,
        url=url,
        adapter="jarvis_cif",
        provider=provider,
        expected_record_id=normalized_record_id,
    )


def _resolve_materials_project_live(
    provider: JsonDict, record_id: str | None, *, timeout_seconds: int
) -> JsonDict:
    url = _live_url(provider, record_id)
    api_key = os.environ.get("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY")
    if not api_key:
        return {
            "status": "blocked",
            "retrieval_status": "blocked_missing_secret",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider) | {"url": url},
        }
    try:
        from mp_api.client import MPRester
    except Exception:
        rest = _fetch_live_source(
            _materials_project_rest_url(record_id),
            timeout_seconds,
            headers={"X-API-KEY": api_key},
        )
        return _live_result_from_fetch(
            rest,
            url=url,
            adapter="materials_project_rest",
            provider=provider,
            expected_record_id=record_id or "mp-149",
        )
    try:
        with MPRester(api_key=api_key) as mpr:
            docs = mpr.materials.summary.search(
                material_ids=[record_id or "mp-149"],
                fields=["material_id", "formula_pretty", "structure"],
            )
        payload = [
            {
                "material_id": str(doc.material_id),
                "formula_pretty": getattr(doc, "formula_pretty", None),
                "structure": doc.structure.as_dict() if getattr(doc, "structure", None) else None,
            }
            for doc in docs
        ]
        if not payload:
            return {
                "status": "review",
                "retrieval_status": "live_empty",
                "raw_hash": None,
                "canonical_candidate_ref": None,
                "live_request": {
                    "network_call_performed": True,
                    "url": url,
                    "response_status_code": 200,
                    "content_type": "application/json",
                    "content_length": 0,
                    "bytes_hashed": 0,
                    "adapter": "materials_project_mp_api",
                    "error_type": None,
                    "error_message": None,
                    "secret_values_exposed": False,
                },
            }
        requested_id = record_id or "mp-149"
        matching_docs = [doc for doc in docs if str(doc.material_id) == requested_id]
        if not matching_docs:
            raise ValueError(
                f"Materials Project response did not match requested record {requested_id}"
            )
        structure = next(
            (doc.structure for doc in matching_docs if getattr(doc, "structure", None)), None
        )
        if structure is None:
            raise ValueError("Materials Project response did not include a structure")
        raw_content = structure_to_cif(structure)
        raw = raw_content.encode("utf-8")
        return {
            "status": "ok",
            "retrieval_status": "live_retrieved",
            "raw_hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
            "raw_content": raw_content,
            "content_format": "cif",
            "canonical_candidate_ref": None,
            "live_request": {
                "network_call_performed": True,
                "url": url,
                "response_status_code": 200,
                "content_type": "application/json",
                "content_length": len(raw),
                "bytes_hashed": len(raw),
                "adapter": "materials_project_mp_api",
                "error_type": None,
                "error_message": None,
                "secret_values_exposed": False,
            },
        }
    except Exception as exc:
        return {
            "status": "review",
            "retrieval_status": "live_failed",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": {
                "network_call_performed": True,
                "url": url,
                "response_status_code": None,
                "content_type": None,
                "content_length": None,
                "bytes_hashed": None,
                "adapter": "materials_project_mp_api",
                "error_type": type(exc).__name__,
                "error_message": _redact_configured_secrets(str(exc), provider=provider)[:240],
                "secret_values_exposed": False,
            },
        }


def _live_result_from_fetch(
    fetch: JsonDict,
    *,
    url: str | None,
    adapter: str,
    provider: JsonDict | None = None,
    expected_record_id: str | None = None,
) -> JsonDict:
    response_status = int(fetch.get("status_code") or 0)
    ok = 200 <= response_status < 300
    raw_content, content_format = _live_structure_content(
        provider, fetch, expected_record_id=expected_record_id
    )
    mp_structure_missing = bool(
        ok
        and provider
        and provider.get("provider_id") == "provider.materials-project"
        and raw_content is None
    )
    pubchem_structure_missing = bool(
        ok
        and provider
        and provider.get("provider_id") == "provider.pubchem"
        and raw_content is None
    )
    structure_missing = mp_structure_missing or pubchem_structure_missing
    content_hash = (
        "sha256:" + hashlib.sha256(raw_content.encode("utf-8")).hexdigest()
        if raw_content is not None
        else None
        if mp_structure_missing
        else _live_fetch_hash(fetch)
    )
    return {
        "status": "ok" if ok and not structure_missing else "review",
        "retrieval_status": "live_retrieved" if ok and not structure_missing else "live_failed",
        "raw_hash": content_hash,
        "raw_content": raw_content,
        "content_format": content_format,
        "canonical_candidate_ref": None,
        "live_request": {
            "network_call_performed": True,
            "url": url,
            "response_status_code": response_status,
            "content_type": fetch.get("content_type"),
            "content_length": fetch.get("content_length"),
            "bytes_hashed": fetch.get("bytes_hashed"),
            "adapter": adapter,
            "error_type": ("ValueError" if structure_missing else fetch.get("error_type")),
            "error_message": (
                "Materials Project response did not match the requested material_id "
                "or did not include its structure"
                if mp_structure_missing
                else "PubChem response did not match the requested CID or include 3D coordinates"
                if pubchem_structure_missing
                else _redact_configured_secrets(
                    str(fetch.get("error_message") or ""), provider=provider
                )
                or None
            ),
            "secret_values_exposed": False,
        },
    }


def _live_fetch_hash(fetch: JsonDict) -> str | None:
    raw_hash = _optional_string(fetch.get("raw_hash"))
    if raw_hash:
        return raw_hash
    if "content" not in fetch and "raw_content" not in fetch:
        return None
    content = fetch.get("content", fetch.get("raw_content"))
    if content is None:
        return None
    raw = content if isinstance(content, bytes) else str(content or "").encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _live_structure_content(
    provider: JsonDict | None,
    fetch: JsonDict,
    *,
    expected_record_id: str | None = None,
) -> tuple[str | None, str | None]:
    """Return a provider response in a format the local structure handoff can read."""
    raw_content = _optional_string(fetch.get("raw_content", fetch.get("content")))
    if raw_content is None:
        return None, None
    if provider and provider.get("provider_id") == "provider.materials-project":
        try:
            payload = json.loads(raw_content)
        except json.JSONDecodeError:
            return None, None
        structure_data = _materials_project_structure_data(
            payload, expected_record_id=expected_record_id
        )
        if structure_data is None:
            return None, None
        try:
            from pymatgen.core import Structure

            return structure_to_cif(Structure.from_dict(structure_data)), "cif"
        except Exception:
            return None, None
    if provider and provider.get("provider_id") == "provider.pubchem":
        try:
            return pubchem_json_to_xyz(raw_content, expected_cid=expected_record_id), "xyz"
        except (KeyError, TypeError, ValueError, IndexError):
            return None, None
    return raw_content, infer_source_content_format(provider or {}, fetch)


def _materials_project_structure_data(
    payload: object, *, expected_record_id: str | None = None
) -> dict[str, object] | None:
    candidates: list[object] = []
    if isinstance(payload, dict):
        data = payload.get("data")
        candidates.extend(data if isinstance(data, list) else [data])
        candidates.append(payload)
    elif isinstance(payload, list):
        candidates.extend(payload)
    for item in candidates:
        if isinstance(item, dict):
            if expected_record_id and str(item.get("material_id") or "") != expected_record_id:
                continue
            structure = item.get("structure")
            if isinstance(structure, dict):
                return structure
    return None


def pubchem_json_to_xyz(raw_content: str, *, expected_cid: str | None) -> str:
    """Convert the requested PubChem 3D record conformer to an adsorbate XYZ file."""
    payload = json.loads(raw_content)
    compounds = payload.get("PC_Compounds") if isinstance(payload, dict) else None
    if not isinstance(compounds, list):
        raise ValueError("PubChem response has no compound record list")
    for compound in compounds:
        if not isinstance(compound, dict):
            continue
        cid = str(((compound.get("id") or {}).get("id") or {}).get("cid") or "")
        if expected_cid and cid != str(expected_cid):
            continue
        atomic_numbers = (compound.get("atoms") or {}).get("element")
        coordinate_sets = compound.get("coords")
        if not isinstance(atomic_numbers, list) or not isinstance(coordinate_sets, list):
            continue
        selected = next(
            (
                coords
                for coords in coordinate_sets
                if any(
                    "3d" in str(item.get("text") or "").lower()
                    for item in coords.get("type", [])
                    if isinstance(item, dict)
                )
            ),
            coordinate_sets[0] if coordinate_sets else None,
        )
        conformers = selected.get("conformers") if isinstance(selected, dict) else None
        if not isinstance(conformers, list) or not conformers:
            continue
        conformer = conformers[0]
        axes = [conformer.get(axis) for axis in ("x", "y", "z")]
        if any(not isinstance(axis, list) for axis in axes):
            continue
        if any(len(axis) != len(atomic_numbers) for axis in axes):
            continue
        from pymatgen.core import Element

        symbols = [Element.from_Z(int(number)).symbol for number in atomic_numbers]
        lines = [str(len(symbols)), f"PubChem CID {cid} 3D conformer"]
        lines.extend(
            f"{symbol} {float(x):.10f} {float(y):.10f} {float(z):.10f}"
            for symbol, x, y, z in zip(symbols, *axes, strict=True)
        )
        return "\n".join(lines) + "\n"
    raise ValueError("PubChem response did not match requested CID or include 3D coordinates")


def _redact_configured_secrets(value: str, *, provider: JsonDict | None) -> str:
    redacted = value
    if provider is None:
        return redacted
    for name in provider.get("auth_requirement", {}).get("secret_env_vars") or []:
        secret = os.environ.get(str(name))
        if secret:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


def structure_to_cif(structure: object) -> str:
    try:
        from pymatgen.io.cif import CifWriter

        return str(CifWriter(structure))
    except Exception as exc:
        raise ValueError(f"failed to serialize provider structure as CIF: {exc}") from exc


def infer_source_content_format(provider: JsonDict, fetch: JsonDict) -> str | None:
    content_type = str(fetch.get("content_type") or "").lower()
    url = str(fetch.get("url") or provider.get("live_url_template") or "").lower()
    provider_id = str(provider.get("provider_id") or "")
    if "cif" in content_type or url.endswith(".cif"):
        return "cif"
    if provider_id in {"provider.cod", "provider.jarvis"}:
        return "cif"
    if provider_id == "provider.nomad":
        if "cif" in content_type:
            return "cif"
        if "xyz" in content_type:
            return "xyz"
        # NOMAD may label the streamed structure as octet-stream.  The
        # format query is still an authoritative part of this adapter's
        # request contract.
        if "format=cif" in url:
            return "cif"
        if "format=xyz" in url:
            return "xyz"
    if "json" in content_type:
        return "json"
    return None


def _fetch_live_source(
    url: str, timeout_seconds: int, headers: dict[str, str] | None = None
) -> JsonDict:
    request_headers = {"User-Agent": LIVE_SOURCE_USER_AGENT}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.urlopen(
            request, timeout=timeout_seconds, context=_ssl_context()
        ) as response:
            content = response.read(LIVE_SOURCE_MAX_BYTES + 1)
            truncated = len(content) > LIVE_SOURCE_MAX_BYTES
            if truncated:
                content = content[:LIVE_SOURCE_MAX_BYTES]
            return {
                "status_code": response.status,
                "content_type": response.headers.get("Content-Type"),
                "content_length": int(response.headers.get("Content-Length") or len(content)),
                "bytes_hashed": len(content),
                "raw_hash": "sha256:" + hashlib.sha256(content).hexdigest(),
                "raw_content": content.decode("utf-8", errors="replace"),
                "adapter": "http",
                "truncated": truncated,
                "error_type": None,
                "error_message": None,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read(512) if exc.fp else b""
        return {
            "status_code": exc.code,
            "content_type": exc.headers.get("Content-Type") if exc.headers else None,
            "content_length": len(body),
            "bytes_hashed": len(body),
            "raw_hash": "sha256:" + hashlib.sha256(body).hexdigest() if body else None,
            "raw_content": body.decode("utf-8", errors="replace") if body else None,
            "adapter": "http",
            "truncated": False,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:240],
        }
    except Exception as exc:
        return {
            "status_code": None,
            "content_type": None,
            "content_length": None,
            "bytes_hashed": None,
            "raw_hash": None,
            "raw_content": None,
            "adapter": "http",
            "truncated": False,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:240],
        }


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _live_headers(provider: JsonDict) -> dict[str, str]:
    provider_id = str(provider["provider_id"])
    if provider_id == "provider.nomad":
        headers = {"Accept": "chemical/x-cif"}
        token = os.environ.get("CHEM_COMPUTE_NOMAD_ACCESS_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers
    return {}


def _live_url(provider: JsonDict, record_id: str | None) -> str | None:
    if str(provider.get("provider_id") or "") == "provider.jarvis":
        normalized_record_id = _jarvis_record_id(record_id)
        return _jarvis_cif_url(normalized_record_id) if normalized_record_id else None
    template = str(provider.get("live_url_template") or "")
    if not template:
        return None
    if "{record_slug}" in template:
        return template.format(record_slug=_record_slug(record_id))
    if "{record_id}" in template:
        return template.format(record_id=record_id or _default_record_id(provider))
    return template


def _jarvis_record_id(record_id: str | None) -> str | None:
    """Validate a JARVIS public record identifier before putting it in a URL."""
    value = _optional_string(record_id)
    if value is None or re.fullmatch(r"JVASP-\d+", value, flags=re.IGNORECASE) is None:
        return None
    return "JVASP-" + value.split("-", 1)[1]


def _jarvis_cif_url(record_id: str) -> str:
    return f"https://www.ctcms.nist.gov/~knc6/jsmol/VASP-FIGS/{record_id}/{record_id}_prem.cif"


def _materials_project_rest_url(record_id: str | None) -> str:
    material_id = record_id or "mp-149"
    return (
        "https://api.materialsproject.org/materials/summary/"
        f"?material_ids={material_id}&fields=material_id,formula_pretty,structure"
    )


def _default_record_id(provider: JsonDict) -> str:
    defaults = {
        "provider.materials-project": "mp-149",
        "provider.cod": "9008467",
        "provider.pubchem": "2244",
        "provider.rcsb-pdb": "1CRN",
    }
    return defaults.get(str(provider["provider_id"]), "")


def _bounded_timeout(value: object) -> int:
    try:
        timeout = int(value)
    except (TypeError, ValueError):
        timeout = 30
    return max(1, min(timeout, 120))


def _empty_live_request(provider: JsonDict) -> JsonDict:
    return {
        "network_call_performed": False,
        "url": _live_url(provider, None),
        "response_status_code": None,
        "content_type": None,
        "content_length": None,
        "bytes_hashed": None,
        "adapter": None,
        "error_type": None,
        "error_message": None,
        "secret_values_exposed": False,
    }


def _source_url(provider: JsonDict, record_id: str | None) -> str | None:
    if str(provider.get("provider_id") or "") == "provider.jarvis":
        normalized_record_id = _jarvis_record_id(record_id)
        if normalized_record_id is None:
            return None
        return f"https://www.ctcms.nist.gov/~knc6/jsmol/{normalized_record_id}.html"
    template = str(provider.get("source_url_template") or "")
    if not template:
        return None
    if "{record_slug}" in template:
        return template.format(record_slug=_record_slug(record_id))
    if "{record_id}" in template:
        return template.format(record_id=record_id or "")
    return template


def _record_slug(record_id: str | None) -> str:
    text = str(record_id or "").strip()
    if text.lower().startswith("cod-"):
        return text[4:]
    return text


def _coalesce_record_id(record_id: object, fixture: object) -> str | None:
    value = _optional_string(record_id)
    if isinstance(fixture, dict):
        value = _optional_string(fixture.get("record_id")) or value
    return value


def _fixture_hash(fixture: object) -> str:
    if isinstance(fixture, dict) and "raw_hash" in fixture:
        raw_hash = _optional_string(fixture.get("raw_hash"))
        if raw_hash:
            return raw_hash
    if isinstance(fixture, dict) and "content" in fixture:
        raw = str(fixture.get("content") or "").encode("utf-8")
    else:
        raw = json.dumps(fixture, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()
