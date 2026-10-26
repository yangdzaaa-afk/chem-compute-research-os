import hashlib

import pytest
from chem_compute_core.contracts import ArtifactBundle, ArtifactReceipt
from chem_compute_md.local_output import parse_md_artifacts


def bundle(tmp_path, text):
    path = tmp_path / "potential.xvg"
    path.write_text(text)
    return ArtifactBundle(
        run_id="run.xvg",
        artifacts=[
            ArtifactReceipt(
                artifact_id="xvg.energy",
                uri=str(path),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                byte_size=path.stat().st_size,
                media_type="text/plain",
                role="analysis",
            )
        ],
    )


def test_verified_xvg_keeps_axes_legends_and_exact_points(tmp_path):
    source = bundle(
        tmp_path,
        """@ title "Energy"
@ xaxis label "Time (ps)"
@ yaxis label "(kJ/mol)"
@ TYPE xy
@ s0 legend "Potential"
@ s1 legend "Kinetic-En."
0 -2 1
0.5 -1.5 1.2
1 -1 1.3
""",
    )
    result = parse_md_artifacts(source, include_plot_data=True)
    plot = result.data["files"][0]["plot_data"]
    assert plot["x_axis_label"] == "Time (ps)"
    assert plot["y_axis_label"] == "(kJ/mol)"
    assert [s["label"] for s in plot["series"]] == ["Potential", "Kinetic-En."]
    assert plot["series"][0]["points"] == [[0, -2], [0.5, -1.5], [1, -1]]
    assert plot["source_sha256"] == source.artifacts[0].sha256
    assert plot["row_count"] == 3


def test_headerless_xvg_does_not_invent_units(tmp_path):
    plot = parse_md_artifacts(bundle(tmp_path, "0 -2\n1 -1\n"), include_plot_data=True).data[
        "files"
    ][0]["plot_data"]
    assert plot["x_axis_label"] == "X (单位未标注)"
    assert plot["y_axis_label"] == "Y (单位未标注)"
    assert "units_not_declared" in plot["warnings"]


@pytest.mark.parametrize(
    "text", ["0 nan\n", "0 -1\n1 -2 3\n", "0 -1\n&\n1 -2\n", "@ TYPE xydy\n0 1 0.1\n"]
)
def test_unsupported_or_invalid_xvg_is_not_silently_plotted(tmp_path, text):
    with pytest.raises(ValueError):
        parse_md_artifacts(bundle(tmp_path, text), include_plot_data=True)


def test_large_xvg_preview_preserves_source_extrema_and_edges(tmp_path):
    rows = [(i, -99 if i == 1234 else 101 if i == 15432 else (i % 7)) for i in range(22000)]
    source = bundle(tmp_path, "\n".join(f"{x} {y}" for x, y in rows) + "\n")
    plot = parse_md_artifacts(source, include_plot_data=True).data["files"][0]["plot_data"]
    points = plot["series"][0]["points"]
    assert len(points) <= 10000
    assert points[0] == [0, 0] and points[-1] == list(rows[-1])
    assert [1234, -99] in points and [15432, 101] in points
    source_points = set(rows)
    assert all(tuple(p) in source_points for p in points)
    assert plot["row_count"] == len(rows)
    assert plot["sampled"] is True


def test_plot_verifies_artifact_bytes_before_consuming(tmp_path):
    source = bundle(tmp_path, "0 -2\n1 -1\n")
    (tmp_path / "potential.xvg").write_text("0 -1\n1 -2\n")
    with pytest.raises(ValueError, match="artifact_hash_mismatch"):
        parse_md_artifacts(source, include_plot_data=True)
