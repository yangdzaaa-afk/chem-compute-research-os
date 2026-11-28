from __future__ import annotations

from chem_compute_vasp.project_engine import VaspProjectEngine


def test_complete_bounded_oszicar_uses_existing_source_bound_parser_and_cleans_temp(tmp_path):
    text = " N E dE d eps ncg rms rms(c)\nDAV: 1 -12.1 -1.2 -0.3 16 0.2\n"
    engine = VaspProjectEngine(None)
    result = engine.progress([{"name": "OSZICAR", "status": "observed", "text": text,
                              "truncated": False}], {"evidence_root": str(tmp_path)})
    history = result["electronic_history"]
    assert history["status"] == "available"
    assert history["electronic_step_count"] == 1
    assert history["scientific_qualification"] == "not_evaluated"
    assert not list(tmp_path.iterdir())


def test_truncated_oszicar_does_not_claim_complete_electronic_history(tmp_path):
    result = VaspProjectEngine(None).progress(
        [{"name": "OSZICAR", "status": "observed", "text": "DAV: 3 -12.1\n", "truncated": True}],
        {"evidence_root": str(tmp_path)})
    assert result["electronic_history"] == {
        "status": "unavailable", "reason": "oszicar_tail_requires_complete_header"}
    assert not list(tmp_path.iterdir())
