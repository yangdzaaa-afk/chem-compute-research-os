from chem_compute_vasp.incar_behavior import implicit_parameter_notes


def test_implicit_defaults_follow_spin_and_restart_inputs():
    notes = implicit_parameter_notes(
        {"ISTART": "0", "LSORBIT": ".TRUE.", "ISMEAR": "-5"}, task_family="static"
    )

    assert "原子电荷密度" in notes["ICHARG"]
    assert "非共线" in notes["LNONCOLLINEAR"]
    assert "对称性" in notes["MAGMOM"]
    assert {"ISTART", "ISPIN", "SIGMA"}.isdisjoint(notes)


def test_implicit_defaults_for_neb_do_not_guess_checkpoint_files():
    notes = implicit_parameter_notes({"NSW": "80"}, task_family="neb")

    assert "各图像目录" in notes["ISTART"]
    assert "若无可用波函数" in notes["ISTART"]
    assert "分子动力学" in notes["IBRION"]
    assert "NSW" not in notes
