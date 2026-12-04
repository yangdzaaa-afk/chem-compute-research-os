from __future__ import annotations

import sys
from types import ModuleType

import pytest

from chem_compute_ml import local_worker


def _module(monkeypatch, name, **attributes):
    module = ModuleType(name)
    module.__dict__.update(attributes)
    monkeypatch.setitem(sys.modules, name, module)
    return module


@pytest.fixture
def worker_runtime(monkeypatch):
    thread_counts = []
    _module(monkeypatch, "torch", set_num_threads=thread_counts.append)
    monkeypatch.setenv("OMP_NUM_THREADS", "3")
    distributions = []

    def version(distribution):
        distributions.append(distribution)
        return "fixture-version"

    monkeypatch.setattr(local_worker.importlib.metadata, "version", version)
    return thread_counts, distributions


@pytest.mark.parametrize("variant", ["generic", "mp", "off", "omol", "polar"])
def test_mace_worker_imports_calculators_without_parent_reexport(
    monkeypatch, worker_runtime, variant
):
    parent = _module(monkeypatch, "mace", __path__=[])
    calculator = object()
    calls = []

    def factory(name):
        def create(**kwargs):
            calls.append((name, kwargs))
            return calculator

        return create

    _module(
        monkeypatch,
        "mace.calculators",
        **{name: factory(name) for name in (
            "MACECalculator", "mace_mp", "mace_off", "mace_omol", "mace_polar"
        )},
    )
    assert not hasattr(parent, "calculators")

    result, package_version = local_worker._calculator({
        "model_id": "mace", "weights_path": "/fixture/mace.model", "device": "cpu",
        "dtype": "float64", "variant": variant, "head": "fixture-head",
    })

    assert result is calculator
    assert package_version == "fixture-version"
    expected_name = "MACECalculator" if variant == "generic" else "mace_" + variant
    expected_weights = (
        {"model_paths": ["/fixture/mace.model"]}
        if variant == "generic" else {"model": "/fixture/mace.model"}
    )
    assert calls == [(expected_name, {
        **expected_weights, "device": "cpu", "default_dtype": "float64", "head": "fixture-head",
    })]
    assert worker_runtime == ([3], ["mace-torch"])


@pytest.mark.parametrize("variant", ["orb_v3", "orbmol"])
def test_orb_worker_imports_nested_modules_without_parent_reexports(
    monkeypatch, worker_runtime, variant
):
    parent = _module(monkeypatch, "orb_models", __path__=[])
    forcefield = _module(monkeypatch, "orb_models.forcefield", __path__=[])
    inference = _module(monkeypatch, "orb_models.forcefield.inference", __path__=[])
    model, adapter, calculator = object(), object(), object()
    loads, constructors = [], []

    def loader(name):
        def load(**kwargs):
            loads.append((name, kwargs))
            return model, adapter

        return load

    _module(
        monkeypatch, "orb_models.forcefield.pretrained",
        orb_v3_conservative_inf_omat=loader("orb_v3"), orbmol_v2=loader("orbmol"),
    )

    def create(**kwargs):
        constructors.append(kwargs)
        return calculator

    _module(monkeypatch, "orb_models.forcefield.inference.calculator", ORBCalculator=create)
    assert not hasattr(parent, "forcefield")
    assert not hasattr(forcefield, "pretrained")
    assert not hasattr(inference, "calculator")

    result, package_version = local_worker._calculator({
        "model_id": "orb", "weights_path": "/fixture/orb.ckpt", "device": "cpu",
        "dtype": "float32", "variant": variant,
    })

    assert result is calculator
    assert package_version == "fixture-version"
    assert loads == [(variant, {
        "weights_path": "/fixture/orb.ckpt", "device": "cpu", "precision": "float32",
        "compile": False,
    })]
    assert constructors == [{
        "model": model, "atoms_adapter": adapter, "device": "cpu", "edge_method": "knn_scipy",
    }]
    assert worker_runtime == ([3], ["orb-models"])
