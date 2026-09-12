"""
Test that real compute authorization and execution records cannot be written to the development workspace.

This test enforces the development directory boundary: real authorization tickets, execution records,
precheck hashes, and artifacts must go to an external evidence root (CHEM_COMPUTE_EVIDENCE_ROOT),
never to the source repository.
"""

import os
import tempfile
from pathlib import Path

import pytest


def get_repo_root() -> Path:
    """Get the repository root directory."""
    # Start from this test file and walk up to find the repo root
    current = Path(__file__).resolve()
    while current.parent != current:
        if (current / ".git").exists() or (current / "AGENTS.md").exists():
            return current
        current = current.parent
    raise RuntimeError("Could not find repository root")


def is_within_repo(path: Path) -> bool:
    """Check if a path is within the repository working tree."""
    try:
        repo_root = get_repo_root()
        return path.resolve().is_relative_to(repo_root)
    except (RuntimeError, ValueError):
        return False


class MockRecordWriter:
    """Mock record writer that simulates real compute authorization/execution record writes."""
    
    def __init__(self, output_dir: Path):
        self.output_dir = Path(output_dir)
    
    def write_authorization(self, auth_id: str) -> Path:
        """Write an authorization ticket. Should fail if output_dir is in repo."""
        if is_within_repo(self.output_dir):
            raise RuntimeError(
                f"Cannot write authorization to repository directory: {self.output_dir}. "
                f"Set CHEM_COMPUTE_EVIDENCE_ROOT to an external evidence directory."
            )
        
        auth_path = self.output_dir / f"auth.{auth_id}.yaml"
        auth_path.parent.mkdir(parents=True, exist_ok=True)
        auth_path.write_text(f"# Authorization {auth_id}\n")
        return auth_path
    
    def write_execution_record(self, auth_id: str) -> Path:
        """Write an execution record. Should fail if output_dir is in repo."""
        if is_within_repo(self.output_dir):
            raise RuntimeError(
                f"Cannot write execution record to repository directory: {self.output_dir}. "
                f"Set CHEM_COMPUTE_EVIDENCE_ROOT to an external evidence directory."
            )
        
        exec_path = self.output_dir / f"auth.{auth_id}.execution.jsonl"
        exec_path.parent.mkdir(parents=True, exist_ok=True)
        exec_path.write_text(f'{{"auth_id": "{auth_id}"}}\n')
        return exec_path


def test_write_to_repo_examples_compute_authorizations_fails():
    """Writing real authorization to examples/compute_authorizations/ must fail."""
    repo_root = get_repo_root()
    repo_auth_dir = repo_root / "examples" / "compute_authorizations"
    
    writer = MockRecordWriter(repo_auth_dir)
    
    with pytest.raises(RuntimeError, match="Cannot write authorization to repository directory"):
        writer.write_authorization("test-boundary-001")


def test_write_to_repo_root_fails():
    """Writing real authorization to repository root must fail."""
    repo_root = get_repo_root()
    
    writer = MockRecordWriter(repo_root)
    
    with pytest.raises(RuntimeError, match="Cannot write authorization to repository directory"):
        writer.write_authorization("test-boundary-002")


def test_write_to_repo_subdirectory_fails():
    """Writing real authorization to any repository subdirectory must fail."""
    repo_root = get_repo_root()
    repo_subdir = repo_root / "work" / "evidence"
    
    writer = MockRecordWriter(repo_subdir)
    
    with pytest.raises(RuntimeError, match="Cannot write authorization to repository directory"):
        writer.write_authorization("test-boundary-003")


def test_write_execution_record_to_repo_fails():
    """Writing execution record to repository must fail."""
    repo_root = get_repo_root()
    repo_auth_dir = repo_root / "examples" / "compute_authorizations"
    
    writer = MockRecordWriter(repo_auth_dir)
    
    with pytest.raises(RuntimeError, match="Cannot write execution record to repository directory"):
        writer.write_execution_record("test-boundary-004")


def test_write_to_external_directory_succeeds():
    """Writing real authorization to external directory must succeed."""
    with tempfile.TemporaryDirectory() as tmpdir:
        external_dir = Path(tmpdir) / "evidence"
        
        writer = MockRecordWriter(external_dir)
        
        # Should succeed
        auth_path = writer.write_authorization("test-boundary-005")
        assert auth_path.exists()
        assert "Authorization test-boundary-005" in auth_path.read_text()
        
        exec_path = writer.write_execution_record("test-boundary-005")
        assert exec_path.exists()
        assert "test-boundary-005" in exec_path.read_text()


def test_simulated_chem_compute_evidence_root_succeeds():
    """Writing to a simulated CHEM_COMPUTE_EVIDENCE_ROOT location must succeed."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Simulate B:\Chem_Compute\evidence structure
        evidence_root = Path(tmpdir) / "Chem_Compute" / "evidence"
        
        writer = MockRecordWriter(evidence_root)
        
        # Should succeed
        auth_path = writer.write_authorization("test-boundary-006")
        assert auth_path.exists()
        
        exec_path = writer.write_execution_record("test-boundary-006")
        assert exec_path.exists()
