from __future__ import annotations

from datetime import UTC, datetime

import pytest
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportObservationReceipt,
    TransportOperation,
    TransportPathDomain,
    TransportReceiptStatus,
)
from chem_compute_vasp.neb_observation import (
    VaspNebImageInput,
    VaspNebObservationRequest,
    VaspNebParserFile,
    parse_vasp_neb_observation,
)
from pydantic import ValidationError

OBSERVED_AT = datetime(2026, 7, 20, 8, 0, tzinfo=UTC)
REMOTE_WORKDIR = "/home/gengzi/yzw/vasp/projects/example/neb"

POSCAR = """Fe O path image
1.0
3.0 0.0 0.0
0.0 3.0 0.0
0.0 0.0 15.0
Fe O
2 1
Selective dynamics
Direct
0.000000 0.000000 0.000000 T T F
0.500000 0.500000 0.000000 T T F
0.250000 0.250000 0.500000 F F F
"""

OSZICAR = """DAV:   1    -0.100000E+02   -0.10000E+02
   6 F= -.10400000E+02 E0= -.10350000E+02  d E =-.20E-02
DAV:   1    -0.105000E+02   -0.10000E+00
   7 F= -.10500000E+02 E0= -.10450000E+02  d E =-.10E-02
"""

OUTCAR = """vasp.6.4.3
 POSITION                                       TOTAL-FORCE (eV/Angst)
 -----------------------------------------------------------------------------------
 0.0 0.0 0.0 9.0 0.0 0.0
 0.0 0.0 0.0 0.0 8.0 0.0
 total drift: 0.0 0.0 0.0
 free  energy   TOTEN  =       -10.400000 eV
 POSITION                                       TOTAL-FORCE (eV/Angst)
 -----------------------------------------------------------------------------------
 0.0 0.0 0.0 0.3 0.0 0.0
 0.0 0.0 0.0 0.0 0.4 0.0
 0.0 0.0 0.0 0.0 0.0 0.5
 total drift: 0.0 0.0 0.0
 free  energy   TOTEN  =       -10.500000 eV
 magnetization (x)

 # of ion       s       p       d       tot
 --------------------------------------------------
     1        0.010   0.020   2.100   2.130
     2        0.010   0.020   2.000   2.030
     3        0.000   0.010   0.020   0.030
 --------------------------------------------------
 tot          0.020   0.050   4.120   4.190
 reached required accuracy - stopping structural energy minimisation
"""


def _transport() -> TransportObservationReceipt:
    return TransportObservationReceipt(
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.FIXTURE,
        transport=TransportKind.FIXTURE,
        target="yzw-cluster",
        client_workdir=None,
        observed_at=OBSERVED_AT,
        status=TransportReceiptStatus.COMPLETED,
    )


def _file(
    image_id: str,
    logical_name: str,
    text: str,
    *,
    truncated: bool = False,
    exists: bool = True,
) -> VaspNebParserFile:
    path = f"{REMOTE_WORKDIR}/{image_id}/{logical_name}"
    text_bytes = len(text.encode("utf-8"))
    return VaspNebParserFile(
        logical_name=logical_name,
        source_ref=f"fixture:{image_id}:{logical_name}",
        requested_path=path,
        resolved_path=path if exists else None,
        exists=exists,
        full_size_bytes=text_bytes + (10 if truncated else 0) if exists else None,
        truncated=truncated,
        text=text if exists else "",
    )


def _request(
    *,
    outcar: VaspNebParserFile | None = None,
    snapshot_runtime_fatal_markers: tuple[str, ...] = (),
) -> VaspNebObservationRequest:
    files = (
        _file("01", "POSCAR", POSCAR),
        _file("01", "CONTCAR", POSCAR.replace("0.250000", "0.300000")),
        _file("01", "OSZICAR", OSZICAR),
        outcar or _file("01", "OUTCAR", OUTCAR),
    )
    return VaspNebObservationRequest(
        request_id="neb-observation:test",
        source_snapshot_id="monitor-snapshot:test",
        observed_at=OBSERVED_AT,
        target="yzw-cluster",
        requested_workdir=REMOTE_WORKDIR,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        transport_receipt=_transport(),
        snapshot_runtime_fatal_markers=snapshot_runtime_fatal_markers,
        snapshot_runtime_fatal_status=("observed" if snapshot_runtime_fatal_markers else "unknown"),
        images=(
            VaspNebImageInput(
                image_id="01",
                role="internal",
                requested_workdir=f"{REMOTE_WORKDIR}/01",
                resolved_workdir=f"{REMOTE_WORKDIR}/01",
                files=files,
            ),
        ),
    )


def test_neb_observation_keeps_snapshot_fatal_global_and_downgrades_image_attribution() -> None:
    result = parse_vasp_neb_observation(_request(snapshot_runtime_fatal_markers=("mpi_abort",)))

    assert result.snapshot_runtime_fatal_markers == ("mpi_abort",)
    assert result.snapshot_runtime_fatal_status == "observed"
    assert "snapshot_runtime_fatal_markers_observed" in result.parser_blockers
    assert result.images[0].runtime_fatal_status == "unknown"
    assert "snapshot_runtime_fatal_not_attributable_to_image" in result.images[0].parser_blockers


def test_neb_observation_preserves_image_fatal_when_snapshot_fatal_is_global() -> None:
    direct_fatal = _request(
        outcar=_file("01", "OUTCAR", OUTCAR + "\nZBRENT: fatal error in bracketing\n"),
        snapshot_runtime_fatal_markers=("mpi_abort",),
    )
    other_image = VaspNebImageInput(
        image_id="02",
        role="final",
        requested_workdir=f"{REMOTE_WORKDIR}/02",
        resolved_workdir=f"{REMOTE_WORKDIR}/02",
        files=(
            _file("02", "POSCAR", POSCAR),
            _file("02", "CONTCAR", POSCAR),
            _file("02", "OSZICAR", OSZICAR),
            _file("02", "OUTCAR", OUTCAR),
        ),
    )

    result = parse_vasp_neb_observation(
        direct_fatal.model_copy(update={"images": (*direct_fatal.images, other_image)})
    )

    direct, other = result.images
    assert direct.runtime_fatal_markers == ("zbrent_fatal_error",)
    assert direct.runtime_fatal_status == "observed"
    assert other.runtime_fatal_markers == ()
    assert other.runtime_fatal_status == "unknown"
    assert "snapshot_runtime_fatal_not_attributable_to_image" not in direct.parser_blockers
    assert "snapshot_runtime_fatal_not_attributable_to_image" in other.parser_blockers
    assert result.snapshot_runtime_fatal_markers == ("mpi_abort",)
    assert "snapshot_runtime_fatal_markers_observed" in result.parser_blockers


def test_neb_observation_parses_latest_complete_records_and_hashes() -> None:
    result = parse_vasp_neb_observation(_request())

    assert result.contract_version == "chem_compute_vasp.neb_observation.v1"
    assert result.operation == "parse"
    assert result.status == "completed"
    assert result.can_promote_to_success is False
    assert result.scientific_qualification_performed is False
    assert result.claim_release_performed is False

    image = result.images[0]
    assert image.ionic_step == 7
    assert image.final_energy_ev == -10.5
    assert image.max_force_ev_per_ang == pytest.approx(0.5)
    assert image.required_accuracy == "reached"
    assert image.runtime_fatal_markers == ()
    assert image.runtime_fatal_status == "none_observed"
    assert image.structure is not None
    assert image.structure.source_file == "CONTCAR"
    assert image.structure.species == ("Fe", "O")
    assert image.structure.counts == (2, 1)
    assert image.structure.atom_count == 3
    assert image.structure.selective_dynamics is True
    assert len(image.structure.cell_representation_sha256) == 64
    assert len(image.structure.species_order_sha256) == 64
    assert len(image.structure.structure_representation_sha256) == 64
    assert image.local_moments_status == "observed"
    assert [moment.species for moment in image.local_moments] == ["Fe", "Fe", "O"]
    assert image.local_moments[-1].total == pytest.approx(0.03)


def test_neb_observation_keeps_absent_tail_markers_unknown_when_truncated() -> None:
    truncated = _file(
        "01",
        "OUTCAR",
        "free  energy   TOTEN  =       -10.500000 eV\n",
        truncated=True,
    )

    result = parse_vasp_neb_observation(_request(outcar=truncated))
    image = result.images[0]

    assert result.status == "partial"
    assert image.required_accuracy == "unknown"
    assert image.runtime_fatal_status == "unknown"
    assert image.max_force_ev_per_ang is None
    assert "outcar_tail_has_no_complete_force_block" in image.parser_blockers
    assert "outcar_truncated_before_required_accuracy_evidence" in image.parser_blockers


def test_neb_observation_reports_fatal_marker_without_promoting_science() -> None:
    fatal_outcar = _file("01", "OUTCAR", OUTCAR + "\nZBRENT: fatal error in bracketing\n")

    result = parse_vasp_neb_observation(_request(outcar=fatal_outcar))
    image = result.images[0]

    assert result.status == "partial"
    assert image.runtime_fatal_markers == ("zbrent_fatal_error",)
    assert image.runtime_fatal_status == "observed"
    assert "runtime_fatal_markers_observed" in image.parser_blockers
    assert result.can_promote_to_success is False


def test_neb_observation_rejects_unterminated_final_force_table() -> None:
    outcar = _file(
        "01",
        "OUTCAR",
        """ POSITION                                       TOTAL-FORCE (eV/Angst)
 -----------------------------------------------------------------------------------
 0.0 0.0 0.0 0.1 0.0 0.0
 0.0 0.0 0.0 0.0 0.2 0.0
 0.0 0.0 0.0 0.0 0.0 0.3
 total drift: 0.0 0.0 0.0
 POSITION                                       TOTAL-FORCE (eV/Angst)
 -----------------------------------------------------------------------------------
 0.0 0.0 0.0 9.0 0.0 0.0
""",
    )

    result = parse_vasp_neb_observation(_request(outcar=outcar))

    assert result.images[0].max_force_ev_per_ang is None
    assert "outcar_tail_has_no_complete_force_block" in result.images[0].parser_blockers


@pytest.mark.parametrize(
    "terminator",
    [
        "tot",
        "tot 0.1",
        "tot NaN 0.050 4.120 4.190",
        "tot 0.020 0.050 Inf 4.190",
    ],
)
def test_neb_observation_requires_complete_local_moment_table_terminator(
    terminator: str,
) -> None:
    outcar = _file(
        "01",
        "OUTCAR",
        OUTCAR.replace(
            " tot          0.020   0.050   4.120   4.190\n",
            f" {terminator}\n",
        ),
    )

    result = parse_vasp_neb_observation(_request(outcar=outcar))

    assert result.images[0].local_moments_status == "incomplete"


def test_neb_observation_rejects_ambiguous_file_sets_and_is_frozen() -> None:
    duplicate = _file("01", "OUTCAR", OUTCAR)
    with pytest.raises(ValidationError, match="file logical names must be unique"):
        VaspNebImageInput(
            image_id="01",
            role="internal",
            requested_workdir=f"{REMOTE_WORKDIR}/01",
            resolved_workdir=f"{REMOTE_WORKDIR}/01",
            files=(duplicate, duplicate),
        )

    result = parse_vasp_neb_observation(_request())
    with pytest.raises(ValidationError):
        result.status = "failed"  # type: ignore[misc]


def test_neb_observation_projects_blocked_check_without_images() -> None:
    blocked_transport = _transport().model_copy(update={"status": TransportReceiptStatus.BLOCKED})
    request = VaspNebObservationRequest(
        request_id="neb-observation:blocked",
        operation="check",
        source_snapshot_id="monitor-snapshot:blocked",
        observed_at=OBSERVED_AT,
        target="yzw-cluster",
        requested_workdir=REMOTE_WORKDIR,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        transport_receipt=blocked_transport,
        images=(),
    )

    result = parse_vasp_neb_observation(request)

    assert result.operation == "check"
    assert result.status == "blocked"
    assert result.images == ()
    assert result.can_promote_to_success is False


def test_neb_observation_rejects_force_summary_fallback() -> None:
    outcar = _file("01", "OUTCAR", "FORCES: max atom 9.0\n")

    result = parse_vasp_neb_observation(_request(outcar=outcar))

    assert result.images[0].max_force_ev_per_ang is None
