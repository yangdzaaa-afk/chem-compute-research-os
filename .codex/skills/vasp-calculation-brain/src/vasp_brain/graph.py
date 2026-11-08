"""Dependency validation shared by handoff contracts and scientific planning."""
from __future__ import annotations


def dependency_layers(nodes: list[dict]) -> tuple[list[list[str]], list[str]]:
    ids = [node["id"] for node in nodes]
    errors = []
    if len(set(ids)) != len(ids):
        errors.append("step IDs must be unique")
    dependencies = {node["id"]: set(node.get("depends_on", [])) for node in nodes}
    for key, values in dependencies.items():
        if key in values:
            errors.append(f"{key}: self dependency")
        for value in values - set(ids):
            errors.append(f"{key}: unknown dependency {value}")
    if errors:
        return [], errors
    layers = []
    completed = set()
    while len(completed) < len(dependencies):
        ready = sorted(key for key, values in dependencies.items() if key not in completed and values <= completed)
        if not ready:
            errors.append("dependency cycle: " + ", ".join(sorted(set(ids) - completed)))
            break
        layers.append(ready)
        completed.update(ready)
    return layers, errors
