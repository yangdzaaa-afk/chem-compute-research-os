from pathlib import Path

import pytest
from chem_compute_ops.project_authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
)


def test_ancestor_alias_preserves_approved_project_spelling(tmp_path):
    root = (tmp_path / "project").resolve()
    root.mkdir()
    alias = tmp_path / "ancestor-alias"
    alias.symlink_to(tmp_path, target_is_directory=True)

    assert_no_reparse_path(root, alias / "project" / "queue.sqlite3")
    # macOS presents /var as /private/var; retain that real system alias too.
    if Path("/var").is_symlink() and root.is_relative_to(Path("/private/var")):
        assert_no_reparse_path(root, Path("/var") / root.relative_to("/private/var") / "queue.sqlite3")


@pytest.mark.parametrize("ancestor_alias", [False, True])
def test_project_link_to_ancestor_is_never_a_system_alias(tmp_path, ancestor_alias):
    root = (tmp_path / "project").resolve()
    root.mkdir()
    (root / "linked").symlink_to(tmp_path, target_is_directory=True)
    path = root / "linked" / "queue.sqlite3"
    if ancestor_alias:
        alias = tmp_path / "ancestor-alias"
        alias.symlink_to(tmp_path, target_is_directory=True)
        path = alias / "project" / "linked" / "queue.sqlite3"

    with pytest.raises(AuthorizationTicketRootPolicyError, match="path_reparse_forbidden"):
        assert_no_reparse_path(root, path)
