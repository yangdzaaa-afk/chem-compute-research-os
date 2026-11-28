"""Thin daily MCP facade; the CLI invokes exactly the same production functions."""

from chem_compute_core.runtime_support import ToolSpec, object_schema
from chem_compute_ops.service_backends import service_action


def tools():
    properties = {
        "project_root": {"type": "string"},
        "config_path": {"type": "string"},
        "probe": {"type": "boolean"},
        "service": {"type": "string", "enum": ["minio", "qdrant", "redis"]},
        "profile": {"type": "string"},
        "connection": {
            "type": "object",
            "description": "Service endpoint, bucket/region or key_prefix; credentials_file reference only.",
        },
        "settings": {
            "type": "object",
            "description": "artifacts: local/minio/mirror; retrieval: local/qdrant/compare; cache: off/redis; optional named profiles and embedding identity.",
        },
        "expected_revision": {"type": "integer", "minimum": 0},
        "source": {"type": "string"},
        "destination": {"type": "string"},
        "artifact_id": {"type": "string"},
        "index_id": {"type": "string"},
        "migration_id": {"type": "string"},
        "kind": {"type": "string", "enum": ["files", "search"]},
        "format": {"type": "string", "enum": ["documents", "sqlite", "jsonl"]},
        "embedding": {
            "type": "object",
            "description": "Explicit provider/model/dimension; optional base_url and api_key_env. No key values.",
        },
        "activate": {"type": "boolean"},
        "query": {"type": "string"},
        "mode": {"type": "string", "enum": ["lexical", "semantic"]},
        "vector": {"type": "array", "items": {"type": "number"}},
        "top_k": {"type": "integer", "minimum": 1, "maximum": 100},
    }
    actions = {
        "status": ("Read project choices; optional read-only connection probe.", [], ["probe"]),
        "connect": (
            "Configure a machine service profile without selecting it for any project.",
            ["service", "connection"],
            ["profile"],
        ),
        "configure": (
            "Select independent project backends; no automatic data migration.",
            ["settings"],
            ["expected_revision"],
        ),
        "file-put": (
            "Copy a project file into local/MinIO/mirrored storage and verify SHA-256; preserve source.",
            ["source"],
            [],
        ),
        "file-get": (
            "Read a registered file into a new project destination and verify SHA-256.",
            ["artifact_id", "destination"],
            [],
        ),
        "file-list": ("List this project's registered file copies.", [], []),
        "file-inspect": ("Inspect registered artifact copy locations.", ["artifact_id"], []),
        "search-import": (
            "Build a versioned retrieval index from documents or existing SQLite/JSONL vectors; preserve sources.",
            ["source"],
            ["format", "embedding", "activate"],
        ),
        "search-query": (
            "Search preserved documents through local/Qdrant retrieval; optionally compare and cache with Redis.",
            [],
            ["query", "mode", "vector", "top_k", "index_id"],
        ),
        "migration-plan": (
            "Preview source-preserving files/search migration; record plan with no target writes.",
            ["source", "settings"],
            ["kind", "format"],
        ),
        "migration-apply": (
            "Copy or rebuild a migration without changing project choices; resume after interruption.",
            ["migration_id"],
            [],
        ),
        "migration-verify": (
            "Verify a migration by reading target contents/vectors and checking hashes/source references.",
            ["migration_id"],
            [],
        ),
        "migration-activate": (
            "Verify and activate a copied migration with configuration conflict detection.",
            ["migration_id"],
            [],
        ),
        "migration-rollback": (
            "Restore previous project choices; retain source and target copies.",
            ["migration_id"],
            [],
        ),
        "migration-status": ("Read migration progress and source inventory.", ["migration_id"], []),
    }
    return [
        ToolSpec(
            name="services_" + action.replace("-", "_"),
            description=description,
            input_schema=object_schema(
                {
                    name: properties[name]
                    for name in ["project_root", "config_path", *required, *optional]
                },
                required=["project_root", *required],
            ),
            handler=_handler(action),
        )
        for action, (description, required, optional) in actions.items()
    ]


def _handler(action):
    return lambda arguments: service_action(action, arguments)
