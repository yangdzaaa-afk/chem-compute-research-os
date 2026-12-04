"""Inject host operations into migrated engine application adapters."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, cast

_CURRENT_RUNTIME: ContextVar[object | None] = ContextVar("chem_project_runtime", default=None)
_DEFAULT_RUNTIME: object | None = None


def configure_project_runtime(runtime: object) -> None:
    global _DEFAULT_RUNTIME
    _DEFAULT_RUNTIME = runtime


@contextmanager
def project_runtime_scope(runtime: object) -> Iterator[None]:
    token = _CURRENT_RUNTIME.set(runtime)
    try:
        yield
    finally:
        _CURRENT_RUNTIME.reset(token)


def _invoke(name: Any, *args: Any, **kwargs: Any) -> Any:
    runtime = _CURRENT_RUNTIME.get() or _DEFAULT_RUNTIME
    if runtime is None:
        raise ValueError("project_host_runtime_not_configured")
    return getattr(runtime, name)(*args, **kwargs)


def run_remote_process(*args: Any, **kwargs: Any) -> Any:
    return _invoke("run_remote_process", *args, **kwargs)


def run_process(*args: Any, **kwargs: Any) -> Any:
    return _invoke("run_process", *args, **kwargs)


def record_daily_execution(*args: Any, **kwargs: Any) -> dict[str, Any]:
    return cast(dict[str, Any], _invoke("record_daily_execution", *args, **kwargs))


def authorization_record_execution(*args: Any, **kwargs: Any) -> dict[str, Any]:
    return cast(dict[str, Any], _invoke("authorization_record_execution", *args, **kwargs))


def record_project_execution(*args: Any, **kwargs: Any) -> dict[str, Any]:
    return cast(dict[str, Any], _invoke("record_project_execution", *args, **kwargs))


def validate_authorization_ticket_scope(*args: Any, **kwargs: Any) -> dict[str, Any]:
    return cast(dict[str, Any], _invoke("validate_authorization_ticket_scope", *args, **kwargs))


def validate_project_lease_scope(*args: Any, **kwargs: Any) -> dict[str, Any]:
    return cast(dict[str, Any], _invoke("validate_project_lease_scope", *args, **kwargs))


def build_remote_log_tail_command(*args: Any, **kwargs: Any) -> Any:
    return _invoke("build_remote_log_tail_command", *args, **kwargs)


def decode_remote_log_tails(*args: Any, **kwargs: Any) -> Any:
    return _invoke("decode_remote_log_tails", *args, **kwargs)


def parse_sacct_jobs(*args: Any, **kwargs: Any) -> Any:
    return _invoke("parse_sacct_jobs", *args, **kwargs)


def directory_path(*args: Any, **kwargs: Any) -> Any:
    return _invoke("directory_path", *args, **kwargs)
