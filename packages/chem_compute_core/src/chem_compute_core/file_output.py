"""Exclusive creation for generated artifacts; never truncate an existing name."""

from __future__ import annotations

import os
import secrets
import stat
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any


def write_new_text(
    path: Path, text: str, *, encoding: str = "utf-8", errors: str = "strict"
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding=encoding, errors=errors) as handle:
        return handle.write(text)


def write_new_bytes(path: Path, data: bytes) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        return handle.write(data)


def publish_new_bytes(
    path: Path,
    data: bytes,
    *,
    parent_fd: int | None = None,
    on_staged: Callable[[str, tuple[int, ...]], None] | None = None,
) -> int:
    """Expose complete new bytes under an exclusive final name.

    Stage in the destination directory, flush and sync the file, then publish
    using a hard link, which fails if the final name already exists. There is
    no replace/copy fallback on filesystems without hard-link support. This is
    one-file atomic visibility, not a multi-file or power-loss transaction.
    A killed process may leave a staging file; unknown staging files are never
    scanned or removed. Cleanup failure after publication leaves a complete
    destination and raises; recovery must inspect it, never remove it blindly.
    Callers own destination scope and write authorization.

    With parent_fd, path must be one filename and all I/O stays relative to the
    caller-owned open directory. Use PinnedOutputDirectory to verify its path
    binding. Unsupported descriptor-relative operations fail without fallback.
    Optional synchronous on_staged requires parent_fd. It receives the exact
    staging filename and immutable file identity after fsync, before the link, and must
    return None. The staged handle/name identity is rechecked after it returns.
    """
    if not isinstance(data, bytes):
        raise TypeError("published file content must be bytes")
    if on_staged is not None and (parent_fd is None or not callable(on_staged)):
        raise ValueError("staged publication callback requires a pinned directory and callable")
    path = Path(path)
    if parent_fd is not None:
        return _publish_at(parent_fd, _single_name(path), data, on_staged=on_staged)
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"cannot replace existing destination: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    staging_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=".chem-publish-", suffix=".tmp", delete=False
        ) as handle:
            staging_path = Path(handle.name)
            written = handle.write(data)
            if written != len(data):
                raise OSError("incomplete staging file write")
            handle.flush()
            os.fsync(handle.fileno())
        os.link(staging_path, path)
        return written
    finally:
        if staging_path is not None:
            primary_error = sys.exception()
            try:
                staging_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                if primary_error is None:
                    raise
                primary_error.add_note(f"staging cleanup failed: {cleanup_error}")


_PINNED_IO_SUPPORTED = all(
    hasattr(os, flag) for flag in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK")
) and {os.open, os.stat, os.link, os.unlink}.issubset(os.supports_dir_fd)


def _single_name(path: Path) -> str:
    name = str(path)
    if name in {"", ".", ".."} or any(c in name for c in "/\\\r\n\0"):
        raise ValueError("pinned publication requires one filename")
    return name


def _file_identity(value: os.stat_result) -> tuple[int, ...]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
        value.st_nlink,
    )


def _fdopen(descriptor: int, mode: str) -> IO[Any]:
    try:
        return os.fdopen(descriptor, mode)
    except BaseException:
        os.close(descriptor)
        raise


def _publish_at(
    parent_fd: int,
    name: str,
    data: bytes,
    *,
    on_staged: Callable[[str, tuple[int, ...]], None] | None = None,
) -> int:
    if not _PINNED_IO_SUPPORTED:
        raise NotImplementedError("pinned file publication requires nofollow dir_fd and hard links")
    if type(parent_fd) is not int or not stat.S_ISDIR(os.fstat(parent_fd).st_mode):
        raise ValueError("publication requires an open parent directory")
    staging = ".chem-publish-" + secrets.token_hex(16) + ".tmp"
    if staging == name:
        raise ValueError("staging and final publication names must differ")
    descriptor = os.open(
        staging,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
        dir_fd=parent_fd,
    )
    staged_identity = None
    try:
        with _fdopen(descriptor, "wb") as handle:
            staged_identity = os.fstat(handle.fileno())
            written = handle.write(data)
            if written != len(data):
                raise OSError("incomplete staging file write")
            handle.flush()
            os.fsync(handle.fileno())
            before_link = os.stat(staging, dir_fd=parent_fd, follow_symlinks=False)
            current = os.fstat(handle.fileno())
            if _file_identity(before_link) != _file_identity(current):
                raise ValueError("pinned staging identity changed")
            if on_staged is not None:
                if on_staged(staging, _file_identity(current)) is not None:
                    raise ValueError("staged publication callback must return None")
                if _file_identity(os.fstat(handle.fileno())) != _file_identity(
                    current
                ) or _file_identity(
                    os.stat(staging, dir_fd=parent_fd, follow_symlinks=False)
                ) != _file_identity(current):
                    raise ValueError("pinned staging identity changed during callback")
            os.link(
                staging, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd, follow_symlinks=False
            )
            published = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            after = os.fstat(handle.fileno())
            if (
                _file_identity(published) != _file_identity(after)
                or (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
                != (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
                or after.st_nlink != 2
            ):
                raise ValueError("pinned publication identity changed; retain final name")
        return written
    finally:
        primary_error = sys.exception()
        try:
            if staged_identity is not None:
                current = os.stat(staging, dir_fd=parent_fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (
                    staged_identity.st_dev,
                    staged_identity.st_ino,
                ):
                    raise ValueError("pinned staging name changed; refusing cleanup")
                os.unlink(staging, dir_fd=parent_fd)
        except (OSError, ValueError) as cleanup_error:
            if primary_error is None:
                raise
            primary_error.add_note(f"staging cleanup failed: {cleanup_error}")


class PinnedAliasRemovalError(ValueError):
    """Report whether an explicitly requested alias unlink may have happened.

    The operation deliberately does not retry. A failure from ``unlink`` can
    lose the reply after the directory entry was removed, while a post-unlink
    verification or directory sync failure leaves the removal known to have
    been attempted and returned. Callers must inspect the pinned directory
    before deciding on any later action.
    """

    def __init__(
        self,
        message: str,
        *,
        unlink_attempted: bool,
        unlink_returned: bool,
        retained_identity: tuple[int, ...] | None = None,
    ) -> None:
        super().__init__(message)
        self.unlink_attempted = unlink_attempted
        self.unlink_returned = unlink_returned
        self.retained_identity = retained_identity


class PinnedOutputDirectory:
    """Pin an existing absolute directory and reject links in every component.

    All child I/O uses its descriptor. A renamed directory cannot redirect writes
    through a replacement path. verify() detects changed naming; it does not
    create an atomic transaction with other path owners or a later parser.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.fd: int | None = None
        self._chain: list[tuple[int, str | None, tuple[int, int]]] = []

    def __enter__(self) -> PinnedOutputDirectory:
        if self.fd is not None:
            raise ValueError("pinned output directory is already open")
        if not _PINNED_IO_SUPPORTED:
            raise NotImplementedError("pinned output requires nofollow directory descriptors")
        if not self.path.is_absolute() or ".." in self.path.parts:
            raise ValueError("pinned output requires an absolute path without traversal")
        try:
            for index, part in enumerate(self.path.parts):
                descriptor = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=self.fd,
                )
                try:
                    identity = os.fstat(descriptor)
                except BaseException:
                    os.close(descriptor)
                    raise
                self._chain.append(
                    (descriptor, None if index == 0 else part, (identity.st_dev, identity.st_ino))
                )
                self.fd = descriptor
            self.verify()
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    @property
    def identity(self) -> tuple[int, int]:
        self.verify()
        return self._chain[-1][2]

    def verify(self) -> None:
        if self.fd is None:
            raise ValueError("pinned output directory is not open")
        for index, (descriptor, name, expected) in enumerate(self._chain):
            if index == 0:
                value = os.fstat(descriptor)
            elif name is None:  # only the root chain entry is unnamed
                raise ValueError("pinned output directory identity changed")
            else:
                value = os.stat(name, dir_fd=self._chain[index - 1][0], follow_symlinks=False)
            if not stat.S_ISDIR(value.st_mode) or (value.st_dev, value.st_ino) != expected:
                raise ValueError("pinned output directory identity changed")

    def read_bytes(self, filename: str, *, max_bytes: int) -> tuple[bytes, tuple[int, ...]]:
        return self._read_bytes(filename, max_bytes=max_bytes, expected_links=1)

    def _read_bytes(
        self, filename: str, *, max_bytes: int, expected_links: int
    ) -> tuple[bytes, tuple[int, ...]]:
        name = _single_name(Path(filename))
        if type(max_bytes) is not int or max_bytes < 0:
            raise ValueError("pinned read requires a nonnegative integer byte budget")
        self.verify()
        before_path = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(before_path.st_mode)
            or before_path.st_size > max_bytes
            or before_path.st_nlink != expected_links
        ):
            raise ValueError("pinned read requires one bounded regular file without aliases")
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        with _fdopen(descriptor, "rb") as handle:
            before = os.fstat(handle.fileno())
            if _file_identity(before_path) != _file_identity(before):
                raise ValueError("pinned output file changed before read")
            data = handle.read(max_bytes + 1)
            after = os.fstat(handle.fileno())
            path_after = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            if (
                len(data) > max_bytes
                or _file_identity(before) != _file_identity(after)
                or _file_identity(after) != _file_identity(path_after)
            ):
                raise ValueError("pinned output file changed during read")
        self.verify()
        return data, _file_identity(after)

    def read_linked_pair(
        self, alias: str, retained: str, *, max_bytes: int
    ) -> tuple[bytes, tuple[int, ...]]:
        """Read exactly two explicit names for one regular inode, without scanning."""
        alias, retained = _single_name(Path(alias)), _single_name(Path(retained))
        if alias == retained:
            raise ValueError("linked pair requires distinct names")
        data, identity = self._read_bytes(retained, max_bytes=max_bytes, expected_links=2)
        other, other_identity = self._read_bytes(alias, max_bytes=max_bytes, expected_links=2)
        if other != data or other_identity != identity:
            raise ValueError("linked pair identity differs")
        if any(
            _file_identity(os.stat(name, dir_fd=self.fd, follow_symlinks=False)) != identity
            for name in (alias, retained)
        ):
            raise ValueError("linked pair changed during read")
        self.verify()
        return data, identity

    def remove_linked_alias(
        self, alias: str, retained: str, *, expected_identity: tuple[int, ...], max_bytes: int
    ) -> tuple[int, ...]:
        """Remove one explicitly verified alias, retaining the other complete file.

        Callers own scope, current deletion authority and provenance. No scanning,
        missing-name success or retry occurs. POSIX stat/unlink is not an atomic
        conditional delete against a malicious concurrent directory owner.
        Any exception may follow an actual unlink; inspect without blind retries.
        """
        if (
            type(expected_identity) is not tuple
            or len(expected_identity) != 7
            or any(type(value) is not int or value < 0 for value in expected_identity)
            or expected_identity[6] != 2
        ):
            raise ValueError("linked alias removal requires an exact two-link identity")
        content, identity = self.read_linked_pair(alias, retained, max_bytes=max_bytes)
        if identity != expected_identity:
            raise ValueError("linked alias differs from selected first observation")
        self.verify()
        try:
            os.unlink(_single_name(Path(alias)), dir_fd=self.fd)
        except BaseException as error:
            raise PinnedAliasRemovalError(
                "staging alias unlink reply was not returned",
                unlink_attempted=True,
                unlink_returned=False,
            ) from error
        after: tuple[int, ...] | None = None
        try:
            self.verify()
            try:
                os.stat(alias, dir_fd=self.fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("removed alias name has reappeared")
            after_content, after = self.read_bytes(retained, max_bytes=max_bytes)
            if after[:5] != identity[:5] or after_content != content:
                raise ValueError("retained file changed during alias removal")
            if self.fd is None:
                raise ValueError("pinned output directory is not open")
            os.fsync(self.fd)
            self.verify()
            return after
        except BaseException as error:
            raise PinnedAliasRemovalError(
                "staging alias unlink completed but postcheck failed",
                unlink_attempted=True,
                unlink_returned=True,
                retained_identity=after,
            ) from error

    def __exit__(self, *_args: object) -> None:
        for descriptor, _, _ in reversed(self._chain):
            os.close(descriptor)
        self._chain.clear()
        self.fd = None
