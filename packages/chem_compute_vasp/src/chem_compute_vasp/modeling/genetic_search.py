from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from chem_compute_core.object_store import (
    ArtifactStore,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_vasp.modeling.adapters import (
    snapshot_from_ase,
    snapshot_to_ase,
)
from chem_compute_vasp.modeling.common import (
    ModelingRequestBase,
    dependency_version,
    require_dependency,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class GeneticSearchRequest(ModelingRequestBase):
    initial_structures: tuple[LocalStructureSnapshot, ...] = Field(min_length=2, max_length=256)
    population_size: int = Field(default=8, ge=2, le=128)
    generations: int = Field(default=3, ge=1, le=100)
    random_seed: int = Field(default=0, ge=0)
    fitness_calculator_ref: str = Field(min_length=1)
    fitness_calculator_version: str = Field(min_length=1)
    fitness_model_ref: str = Field(min_length=1)
    fitness_model_version: str = Field(min_length=1)
    fitness_model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_policy_ref: str = Field(default="tournament_v1", min_length=1)
    crossover_probability: float = Field(default=0.6, ge=0, le=1)
    mutation_probability: float = Field(default=0.4, ge=0, le=1)

    @model_validator(mode="after")
    def validate_search_policy(self) -> GeneticSearchRequest:
        if self.crossover_probability + self.mutation_probability <= 0:
            raise ValueError("at least one GA operation probability must be positive")
        if self.population_size > len(self.initial_structures):
            raise ValueError("population_size cannot exceed initial_structures")
        return self


class GeneticCandidateRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(min_length=1)
    structure: LocalStructureSnapshot
    generation: int = Field(ge=0)
    parent_candidate_ids: tuple[str, ...] = ()
    operation: str = Field(min_length=1)
    fitness: float
    fitness_calculator_ref: str = Field(min_length=1)
    fitness_calculator_version: str = Field(min_length=1)
    fitness_model_ref: str = Field(min_length=1)
    fitness_model_version: str = Field(min_length=1)
    fitness_model_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    structure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class GeneticSearchSession(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: str = Field(min_length=1)
    request_id: str = Field(min_length=1)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    current_generation: int = Field(ge=0)
    random_seed: int = Field(ge=0)
    rng_state: tuple[str, tuple[int, ...], int, int, float]
    candidates: tuple[GeneticCandidateRecord, ...] = ()
    algorithm_id: str = "ase_ga.OperationSelector+Population"
    algorithm_version: str = Field(min_length=1)
    model_provenance: dict[str, str]
    decision_context: Any
    qualification_ceiling: str = "engineering_validation"
    checkpoint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def serialize_genetic_search_session(session: GeneticSearchSession) -> bytes:
    payload = session.model_dump(mode="json")
    payload["checkpoint_sha256"] = ""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    payload["checkpoint_sha256"] = digest
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def deserialize_genetic_search_session(payload: bytes) -> GeneticSearchSession:
    data = json.loads(payload.decode("utf-8"))
    expected = data.get("checkpoint_sha256")
    data["checkpoint_sha256"] = ""
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    actual = hashlib.sha256(encoded).hexdigest()
    if expected != actual:
        raise ValueError("genetic search checkpoint hash mismatch")
    data["checkpoint_sha256"] = expected
    return GeneticSearchSession.model_validate(data)


def persist_genetic_search_session(
    store: ArtifactStore,
    request: ObjectStoreWriteRequest,
    session: GeneticSearchSession,
) -> ObjectStoreWriteReceipt:
    """Persist through the injected Core store; authority remains caller-owned."""
    payload = serialize_genetic_search_session(session)
    write_request = request.model_copy(
        update={
            "content": payload,
            "media_type": "application/vnd.chem-compute.genetic-search+json",
            "producer_ref": "chem_compute_vasp.genetic_search",
            "purpose": "persist resumable GA candidate provenance",
        }
    )
    return store.write(write_request)


def run_genetic_search(
    request: GeneticSearchRequest,
    *,
    fitness: Callable[[LocalStructureSnapshot], float],
    resume_from: GeneticSearchSession | None = None,
) -> GeneticSearchSession:
    """Run a bounded ASE-GA candidate search; fitness is prescreen-only."""
    request.validate_decisions(require_context=True)
    require_dependency("ase")
    require_dependency("ase-ga", "ase_ga")
    import numpy as np
    from ase import Atoms
    from ase_ga.cutandsplicepairing import CutAndSplicePairing
    from ase_ga.offspring_creator import OperationSelector
    from ase_ga.standardmutations import RattleMutation

    input_sha = _hash(request.model_dump(mode="json", exclude={"decision_context", "generations"}))
    if resume_from is not None:
        if resume_from.input_sha256 != input_sha or resume_from.request_id != request.request_id:
            raise ValueError("genetic search resume checkpoint does not match request")
        if resume_from.current_generation >= request.generations:
            return resume_from
        rng = np.random.RandomState()
        rng.set_state(
            (
                resume_from.rng_state[0],
                np.asarray(resume_from.rng_state[1], dtype=np.uint32),
                resume_from.rng_state[2],
                resume_from.rng_state[3],
                resume_from.rng_state[4],
            )
        )
        records = list(resume_from.candidates)
        population = [
            snapshot_to_ase(item.structure)
            for item in records
            if item.generation == resume_from.current_generation
        ]
        population_ids = [
            item.candidate_id
            for item in records
            if item.generation == resume_from.current_generation
        ]
        next_index = len(records)
        start_generation = resume_from.current_generation + 1
    else:
        rng = np.random.RandomState(request.random_seed)
        initial = _deduplicate_initial_structures(request.initial_structures)
        if len(initial) < request.population_size:
            raise ValueError("initial_structures do not contain enough unique candidates")
        population = [snapshot_to_ase(item) for item in initial[: request.population_size]]
        population_ids = []
        records = []
        next_index = 0
        for snapshot, _atoms in zip(initial[: request.population_size], population, strict=True):
            record = _record(
                request,
                snapshot,
                generation=0,
                parent_ids=(),
                operation="initial_population",
                fitness=float(fitness(snapshot)),
                index=next_index,
            )
            records.append(record)
            population_ids.append(record.candidate_id)
            next_index += 1
        start_generation = 1

    blmin = _minimum_distance_map(population[0])
    crossover = CutAndSplicePairing(Atoms(), len(population[0]), blmin, rng=rng)
    mutation = RattleMutation(blmin, len(population[0]), rattle_strength=0.2, rng=rng)
    selector = OperationSelector(
        [request.crossover_probability, request.mutation_probability],
        [crossover, mutation],
        rng=rng,
    )

    for generation in range(start_generation, request.generations + 1):
        scored = sorted(
            zip(population, population_ids, strict=True),
            key=lambda item: _fitness_for_id(records, item[1]),
        )
        children: list[tuple[Atoms, tuple[str, ...], str]] = []
        attempts = 0
        while len(children) < request.population_size and attempts < request.population_size * 8:
            attempts += 1
            operator = selector.get_operator()
            if operator.get_min_inputs() == 2:
                parents = [scored[0][0].copy(), scored[1][0].copy()]
                parent_ids: tuple[str, ...] = (scored[0][1], scored[1][1])
            else:
                parent_index = int(rng.randint(len(scored)))
                parents = [scored[parent_index][0].copy()]
                parent_ids = (scored[parent_index][1],)
            for parent, parent_id in zip(parents, parent_ids, strict=True):
                parent.info["confid"] = parent_id
                parent.info["key_value_pairs"] = {"raw_score": -_fitness_for_id(records, parent_id)}
                parent.info["data"] = {}
            child, description = operator.get_new_individual(parents)
            if child is not None:
                children.append((child, parent_ids, description))
        if not children:
            raise RuntimeError("ASE-GA produced no legal offspring within the attempt bound")
        new_population: list[Atoms] = []
        new_ids: list[str] = []
        for child, parent_ids, description in children[: request.population_size]:
            snapshot = snapshot_from_ase(
                child, structure_id=f"{request.request_id}.ga-{next_index:05d}"
            )
            record = _record(
                request,
                snapshot,
                generation=generation,
                parent_ids=parent_ids,
                operation=description,
                fitness=float(fitness(snapshot)),
                index=next_index,
            )
            records.append(record)
            new_population.append(child)
            new_ids.append(record.candidate_id)
            next_index += 1
        combined = list(zip(population, population_ids, strict=True)) + list(
            zip(new_population, new_ids, strict=True)
        )
        combined.sort(key=lambda item: _fitness_for_id(records, item[1]))
        population, population_ids = (
            [item[0] for item in combined[: request.population_size]],
            [item[1] for item in combined[: request.population_size]],
        )

    state: Any = rng.get_state()
    provisional = GeneticSearchSession(
        session_id=f"{request.request_id}.session",
        request_id=request.request_id,
        input_sha256=input_sha,
        current_generation=request.generations,
        random_seed=request.random_seed,
        rng_state=(
            state[0],
            tuple(int(v) for v in state[1]),
            int(state[2]),
            int(state[3]),
            float(state[4]),
        ),
        candidates=tuple(records),
        algorithm_version=f"ase-ga {dependency_version('ase-ga')}; ase {dependency_version('ase')}",
        model_provenance={
            "calculator_ref": request.fitness_calculator_ref,
            "calculator_version": request.fitness_calculator_version,
            "model_ref": request.fitness_model_ref,
            "model_version": request.fitness_model_version,
            "weights_sha256": request.fitness_model_sha256,
        },
        decision_context=request.decision_context,
        checkpoint_sha256="0" * 64,
    )
    payload = provisional.model_dump(mode="json")
    payload["checkpoint_sha256"] = ""
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return provisional.model_copy(update={"checkpoint_sha256": digest})


def _record(
    request: GeneticSearchRequest,
    snapshot: LocalStructureSnapshot,
    *,
    generation: int,
    parent_ids: tuple[str, ...],
    operation: str,
    fitness: float,
    index: int,
) -> GeneticCandidateRecord:
    return GeneticCandidateRecord(
        candidate_id=f"{request.request_id}.ga-{index:05d}",
        structure=snapshot,
        generation=generation,
        parent_candidate_ids=parent_ids,
        operation=operation,
        fitness=fitness,
        fitness_calculator_ref=request.fitness_calculator_ref,
        fitness_calculator_version=request.fitness_calculator_version,
        fitness_model_ref=request.fitness_model_ref,
        fitness_model_version=request.fitness_model_version,
        fitness_model_sha256=request.fitness_model_sha256,
        structure_sha256=snapshot.content_sha256,
    )


def _fitness_for_id(records: list[GeneticCandidateRecord], candidate_id: str) -> float:
    return next(item.fitness for item in records if item.candidate_id == candidate_id)


def _minimum_distance_map(atoms: Any) -> dict[tuple[int, int], float]:
    numbers = sorted(set(int(value) for value in atoms.get_atomic_numbers()))
    return {(left, right): 0.5 for left in numbers for right in numbers}


def _deduplicate_initial_structures(
    snapshots: tuple[LocalStructureSnapshot, ...],
) -> tuple[LocalStructureSnapshot, ...]:
    seen: set[str] = set()
    unique: list[LocalStructureSnapshot] = []
    for snapshot in snapshots:
        if snapshot.content_sha256 in seen:
            continue
        seen.add(snapshot.content_sha256)
        unique.append(snapshot)
    return tuple(unique)


def _hash(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
