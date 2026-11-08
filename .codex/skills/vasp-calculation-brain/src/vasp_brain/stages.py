"""Resolve explicitly declared setting inheritance without implicit merging."""
from __future__ import annotations

from .graph import dependency_layers
from .predicates import normalize_settings


def resolve_stage_settings(raw_stages: list) -> tuple[dict, list[str]]:
    records, errors = {}, []
    for item in raw_stages:
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]:
            records[item["id"]] = item
    graph = []
    for key, item in records.items():
        source = item.get("inherit_from")
        if source is not None and (not isinstance(source, str) or not source):
            errors.append(key + ": inherit_from must be one nonempty stage ID")
            source = None
        graph.append({"id": key, "depends_on": [source] if source else []})
    layers, graph_errors = dependency_layers(graph)
    errors.extend(graph_errors)
    resolved = {}
    for layer in layers:
        for key in layer:
            item = records[key]
            source = item.get("inherit_from")
            inherited, origins = {}, {}
            if isinstance(source, str) and source in resolved:
                parent = records[source]
                dependencies = item.get("depends_on", [])
                if not isinstance(dependencies, list) or source not in dependencies:
                    errors.append(key + ": inheritance source must be a direct dependency")
                if parent.get("action") in {"exclude", "defer", "historical"}:
                    errors.append(key + ": inactive/history stage cannot silently supply current settings")
                parent_branch, branch = parent.get("branch"), item.get("branch")
                if parent_branch and branch and parent_branch != branch:
                    errors.append(key + ": inheritance crosses alternative branches")
                inherited = dict(resolved[source]["effective_settings"])
                origins = dict(resolved[source]["setting_origins"])
            explicit = item.get("settings", {})
            if not isinstance(explicit, dict):
                explicit = {}
            try:
                explicit = normalize_settings(explicit)
            except (ValueError, TypeError) as exc:
                errors.append(key + ": invalid setting value: " + str(exc))
                explicit = {}
            overrides = {tag: {"before": inherited[tag], "after": value}
                         for tag, value in explicit.items() if tag in inherited and inherited[tag] != value}
            inherited.update(explicit)
            origins.update({tag: key for tag in explicit})
            resolved[key] = {"effective_settings": inherited, "setting_origins": origins,
                             "setting_overrides": overrides}
    return resolved, errors
