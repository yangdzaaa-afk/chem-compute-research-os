from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

HygieneMode = Literal["preflight", "submit"]

TEXT_INPUT_NAMES = {
    "INCAR",
    "KPOINTS",
    "POSCAR",
    "POTCAR",
    "control",
    "input",
}
TEXT_INPUT_SUFFIXES = {
    ".gjf",
    ".com",
    ".inp",
    ".in",
    ".mdp",
    ".ndx",
    ".top",
    ".itp",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
    ".md",
    ".txt",
    ".sh",
    ".sbatch",
    ".pbs",
    ".data",
}
RESULT_OR_BINARY_NAMES = {
    "WAVECAR",
    "CHGCAR",
    "vasprun.xml",
}
RESULT_OR_BINARY_SUFFIXES = {
    ".chk",
    ".rwf",
    ".gbw",
    ".xml",
    ".log",
    ".out",
    ".err",
    ".fchk",
}
MAX_TEXT_INPUT_BYTES = 16 * 1024 * 1024
UTF8_BOM = b"\xef\xbb\xbf"


@dataclass(frozen=True)
class TextHygienePolicy:
    max_file_bytes: int = MAX_TEXT_INPUT_BYTES
    preflight_issue_status: str = "BLOCK"
    treat_potcar_as_text_input: bool = False


@dataclass(frozen=True)
class TextHygieneFinding:
    file_name: str
    path: str
    role: str
    issue: str
    severity: str
    action: str


@dataclass(frozen=True)
class TextHygieneProvenance:
    file_name: str
    path: str
    role: str
    issue: str
    action: str
    timestamp_utc: str


@dataclass(frozen=True)
class TextHygieneResult:
    status: str
    workdir: str
    mode: HygieneMode
    scanned_files: list[str]
    skipped_files: list[dict[str, str]]
    findings: list[TextHygieneFinding]
    provenance: list[TextHygieneProvenance]

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "workdir": self.workdir,
            "mode": self.mode,
            "scanned_files": self.scanned_files,
            "skipped_files": self.skipped_files,
            "findings": [asdict(item) for item in self.findings],
            "provenance": [asdict(item) for item in self.provenance],
        }


def scan_text_inputs_in_workdir(
    workdir: str | Path,
    *,
    policy: TextHygienePolicy | None = None,
) -> TextHygieneResult:
    active_policy = policy or TextHygienePolicy()
    root = Path(workdir).resolve()
    findings: list[TextHygieneFinding] = []
    scanned: list[str] = []
    skipped: list[dict[str, str]] = []
    for path, role, skip_reason in iter_hygiene_candidates(root, active_policy):
        if skip_reason:
            skipped.append({"path": str(path), "reason": skip_reason})
            continue
        scanned.append(str(path))
        data = path.read_bytes()
        findings.extend(find_text_hygiene_issues(path, role, data, active_policy))
    status = active_policy.preflight_issue_status if findings else "ok"
    return TextHygieneResult(
        status=status,
        workdir=str(root),
        mode="preflight",
        scanned_files=scanned,
        skipped_files=skipped,
        findings=findings,
        provenance=[],
    )


def normalize_text_inputs_in_workdir(
    workdir: str | Path,
    *,
    mode: HygieneMode = "submit",
    policy: TextHygienePolicy | None = None,
) -> TextHygieneResult:
    active_policy = policy or TextHygienePolicy()
    root = Path(workdir).resolve()
    findings: list[TextHygieneFinding] = []
    provenance: list[TextHygieneProvenance] = []
    scanned: list[str] = []
    skipped: list[dict[str, str]] = []
    for path, role, skip_reason in iter_hygiene_candidates(root, active_policy):
        if skip_reason:
            skipped.append({"path": str(path), "reason": skip_reason})
            continue
        scanned.append(str(path))
        data = path.read_bytes()
        file_findings = find_text_hygiene_issues(path, role, data, active_policy)
        findings.extend(file_findings)
        if mode == "submit" and file_findings:
            rewritten, records = normalize_text_bytes(path, role, data, file_findings)
            path.write_bytes(rewritten)
            provenance.extend(records)
    if mode == "submit":
        unrepaired_findings = [finding for finding in findings if finding.action == "manual_review"]
        status = active_policy.preflight_issue_status if unrepaired_findings else "ok"
    else:
        status = active_policy.preflight_issue_status if findings else "ok"
    return TextHygieneResult(
        status=status,
        workdir=str(root),
        mode=mode,
        scanned_files=scanned,
        skipped_files=skipped,
        findings=findings,
        provenance=provenance,
    )


def iter_hygiene_candidates(
    root: Path,
    policy: TextHygienePolicy,
) -> list[tuple[Path, str, str | None]]:
    if not root.exists():
        return []
    candidates: list[tuple[Path, str, str | None]] = []
    for path in sorted(item for item in root.iterdir() if item.is_file()):
        role = classify_text_input_role(path, policy=policy)
        if role is None:
            continue
        skip_reason = skip_hygiene_reason(path, role, policy)
        candidates.append((path, role, skip_reason))
    return candidates


def classify_text_input_role(
    path: str | Path,
    *,
    policy: TextHygienePolicy | None = None,
) -> str | None:
    active_policy = policy or TextHygienePolicy()
    candidate = Path(path)
    name = candidate.name
    suffix = candidate.suffix.lower()
    if name in RESULT_OR_BINARY_NAMES or suffix in RESULT_OR_BINARY_SUFFIXES:
        return None
    if name == "POTCAR" and not active_policy.treat_potcar_as_text_input:
        return None
    if name in {"INCAR", "KPOINTS", "POSCAR"}:
        return f"vasp:{name.lower()}"
    if name == "POTCAR":
        return "vasp:potcar_text_input"
    if suffix in {".gjf", ".com"}:
        return "gaussian:input"
    if suffix == ".inp":
        return "generic_quantum:input"
    if suffix == ".in":
        return "qe_or_lammps:input"
    if suffix in {".sh", ".sbatch", ".pbs"}:
        return "scheduler:script"
    if name in {"control", "input"}:
        return "xtb_crest:text_input"
    if suffix == ".data":
        return "lammps:data"
    if suffix in {".mdp", ".ndx", ".top", ".itp"}:
        return "gromacs:text_input"
    if suffix in {".json", ".yaml", ".yml", ".csv", ".md", ".txt"}:
        return "metadata:text"
    if suffix in TEXT_INPUT_SUFFIXES or name in TEXT_INPUT_NAMES:
        return "generic:text_input"
    return None


def skip_hygiene_reason(path: Path, role: str, policy: TextHygienePolicy) -> str | None:
    _ = role
    if path.stat().st_size > policy.max_file_bytes:
        return "file_too_large"
    sample = path.read_bytes()
    if is_probably_binary(sample):
        return "binary_file"
    return None


def find_text_hygiene_issues(
    path: Path,
    role: str,
    data: bytes,
    policy: TextHygienePolicy,
) -> list[TextHygieneFinding]:
    findings: list[TextHygieneFinding] = []
    if data.startswith(UTF8_BOM):
        findings.append(
            TextHygieneFinding(
                file_name=path.name,
                path=str(path),
                role=role,
                issue="utf8_bom",
                severity=policy.preflight_issue_status,
                action="remove_utf8_bom",
            )
        )
    if b"\r\n" in data or b"\r" in data.replace(b"\r\n", b""):
        findings.append(
            TextHygieneFinding(
                file_name=path.name,
                path=str(path),
                role=role,
                issue="crlf",
                severity=policy.preflight_issue_status,
                action="normalize_lf",
            )
        )
    try:
        data[len(UTF8_BOM) if data.startswith(UTF8_BOM) else 0 :].decode("utf-8")
    except UnicodeDecodeError:
        findings.append(
            TextHygieneFinding(
                file_name=path.name,
                path=str(path),
                role=role,
                issue="utf8_decode_error",
                severity=policy.preflight_issue_status,
                action="manual_review",
            )
        )
    return findings


def normalize_text_bytes(
    path: Path,
    role: str,
    data: bytes,
    findings: list[TextHygieneFinding],
) -> tuple[bytes, list[TextHygieneProvenance]]:
    rewritten = data
    records: list[TextHygieneProvenance] = []
    timestamp = utc_timestamp()
    issues = {finding.issue for finding in findings}
    if "utf8_bom" in issues:
        rewritten = rewritten.removeprefix(UTF8_BOM)
        records.append(
            TextHygieneProvenance(
                file_name=path.name,
                path=str(path),
                role=role,
                issue="utf8_bom",
                action="removed_utf8_bom",
                timestamp_utc=timestamp,
            )
        )
    if "crlf" in issues:
        rewritten = rewritten.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        records.append(
            TextHygieneProvenance(
                file_name=path.name,
                path=str(path),
                role=role,
                issue="crlf",
                action="normalized_lf",
                timestamp_utc=timestamp,
            )
        )
    return rewritten, records


def is_probably_binary(data: bytes) -> bool:
    if b"\x00" in data:
        return True
    if not data:
        return False
    control_bytes = sum(1 for byte in data[:4096] if byte < 9 or 14 <= byte < 32)
    return control_bytes / min(len(data), 4096) > 0.05


def write_text_lf(path: str | Path, text: str) -> None:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"
    Path(path).write_text(normalized, encoding="utf-8", newline="\n")


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
