"""A small, source-shared JSON ledger operation for local and SSH execution."""

from __future__ import annotations

import inspect


def recovery_ledger_operation(path_text, scope_text, entry=None):
    """Check without mutation, or append once under a bounded native process lock.

    Keep this function standard-library-only: its exact source also runs remotely.
    POSIX directory descriptors pin the checked parent during publication. Windows
    uses component/reparse checks and native byte-range locking.
    """
    import contextlib
    import errno
    import json
    import os
    import stat
    import time
    import uuid
    from pathlib import Path

    maximum_bytes = 8 * 1024 * 1024
    root, path = Path(scope_text), Path(path_text)
    if not root.is_absolute() or not path.is_absolute() or ".." in (*root.parts, *path.parts):
        raise ValueError("recovery_ledger_path_invalid")
    relative = path.relative_to(root)
    if not relative.parts:
        raise ValueError("recovery_ledger_path_is_root")

    def reject_link(candidate):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            return
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("recovery_ledger_reparse_forbidden")

    def check_components():
        current = root
        reject_link(current)
        if not root.is_dir():
            raise ValueError("recovery_ledger_scope_missing")
        for part in relative.parts:
            current /= part
            reject_link(current)
        lock = path.with_name(f".{path.name}.lock")
        reject_link(lock)
        if lock.exists():
            info = lock.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("recovery_ledger_lock_invalid")
        nearest = path.parent
        while not nearest.exists():
            nearest = nearest.parent
        if not os.access(nearest, os.W_OK | os.X_OK):
            raise PermissionError("recovery_ledger_parent_not_writable")

    check_components()
    with contextlib.ExitStack() as stack:
        # Pin each existing/created POSIX directory rather than following a link
        # between validation and rename. There is no remote dependency to install.
        directory_fd = None
        if os.name != "nt":
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            directory_fd = os.open(root, flags)
            stack.callback(os.close, directory_fd)
            for part in relative.parts[:-1]:
                try:
                    next_fd = os.open(part, flags, dir_fd=directory_fd)
                except FileNotFoundError:
                    if entry is None:
                        return {"status": "PASS", "ledger_path": str(path), "exists": False}
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(part, mode=0o700, dir_fd=directory_fd)
                    next_fd = os.open(part, flags, dir_fd=directory_fd)
                directory_fd = next_fd
                stack.callback(os.close, next_fd)
        elif entry is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            check_components()

        def open_file(name, flags):
            flags |= getattr(os, "O_BINARY", 0)
            if directory_fd is not None:
                return os.open(name, flags | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
            check_components()
            return os.open(path.parent / name, flags, 0o600)

        def read_payload():
            try:
                descriptor = open_file(path.name, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
            except FileNotFoundError:
                return {"entries": []}, False
            with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError("recovery_ledger_regular_single_link_file_required")
                if info.st_size > maximum_bytes:
                    raise ValueError("recovery_ledger_size_limit")
                payload = json.loads(stream.read(maximum_bytes + 1))
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("entries"), list)
                or any(not isinstance(item, dict) for item in payload["entries"])
            ):
                raise ValueError("recovery_ledger_schema_invalid")
            return payload, True

        if entry is None:
            _, exists = read_payload()
            return {"status": "PASS", "ledger_path": str(path), "exists": exists}
        if (
            not entry.get("replacement_job_id")
            or not entry.get("workdir")
            or not entry.get("target")
        ):
            raise ValueError("recovery_ledger_entry_identity_required")

        lock_fd = open_file(
            f".{path.name}.lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NONBLOCK", 0)
        )
        stack.callback(os.close, lock_fd)
        lock_info = os.fstat(lock_fd)
        if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_nlink != 1:
            raise ValueError("recovery_ledger_lock_invalid")
        deadline = time.monotonic() + 5
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    if os.fstat(lock_fd).st_size == 0:
                        os.write(lock_fd, b"0")
                    os.lseek(lock_fd, 0, os.SEEK_SET)
                    msvcrt.locking(lock_fd, msvcrt.LK_NBLCK, 1)
                    stack.callback(msvcrt.locking, lock_fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    stack.callback(fcntl.flock, lock_fd, fcntl.LOCK_UN)
                break
            except OSError as exc:
                if exc.errno not in {errno.EAGAIN, errno.EACCES, errno.EDEADLK}:
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError("recovery_ledger_lock_timeout") from exc
                time.sleep(0.02)

        payload, _ = read_payload()
        for previous in payload["entries"]:
            if (
                previous.get("replacement_job_id") == entry["replacement_job_id"]
                and previous.get("workdir") == entry["workdir"]
                and previous.get("target", entry["target"]) == entry["target"]
            ):
                fields = (
                    "supersedes_job_ids",
                    "recovery_reason",
                    "logical_task_id",
                    "recovery_proposal_id",
                    "parent_task_id",
                    "parent_run_id",
                    "parent_attempt_id",
                    "attempt_id",
                )
                if any(previous.get(key) != entry.get(key) for key in fields):
                    raise ValueError("recovery_ledger_entry_conflict")
                return {
                    "status": "ok",
                    "ledger_path": str(path),
                    "appended": False,
                    "entry": previous,
                }
        payload["entries"].append(entry)
        content = (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode("utf-8")
        if len(content) > maximum_bytes:
            raise ValueError("recovery_ledger_size_limit")
        temporary = f".{path.name}.{uuid.uuid4().hex}.tmp"
        try:
            descriptor = open_file(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            check_components()
            if directory_fd is not None:
                os.replace(temporary, path.name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
                os.fsync(directory_fd)
            else:
                os.replace(path.parent / temporary, path)
        finally:
            try:
                if directory_fd is not None:
                    os.unlink(temporary, dir_fd=directory_fd)
                else:
                    (path.parent / temporary).unlink()
            except FileNotFoundError:
                pass
        return {"status": "ok", "ledger_path": str(path), "appended": True, "entry": entry}


def remote_ledger_script() -> str:
    """Build from current source so local and remote validation cannot drift."""
    return (
        inspect.getsource(recovery_ledger_operation)
        + "\nimport json, sys\n"
        + "try:\n"
        + "    result = recovery_ledger_operation(*json.loads(sys.argv[1]))\n"
        + "except Exception as exc:\n"
        + "    result = {'status': 'BLOCK', 'failure_class': type(exc).__name__, 'error': str(exc)}\n"
        + "print(json.dumps(result))\n"
    )
