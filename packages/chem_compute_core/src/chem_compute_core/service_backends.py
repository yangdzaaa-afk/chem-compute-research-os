"""Optional daily backends. Existing retained scientific archives keep their contracts."""

from __future__ import annotations

import math
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ServiceConnection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    endpoint: str
    region: str = "us-east-1"
    bucket: str = "chem-compute"
    key_prefix: str = "chem-compute"
    credentials_file: str | None = None
    timeout_seconds: int = Field(default=10, ge=1, le=60)

    @field_validator("endpoint")
    @classmethod
    def endpoint_without_credentials(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https", "redis", "rediss"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("service_endpoint_requires_credential_free_url")
        return value.rstrip("/")


class EmbeddingSettings(BaseModel):
    """An explicit model choice; enabling Qdrant never chooses a model or buys API calls."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    dimension: int = Field(gt=0, le=65536)
    base_url: str | None = None
    api_key_env: str = Field(default="OPENAI_API_KEY", pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")

    @field_validator("base_url")
    @classmethod
    def safe_provider_url(cls, value: Any) -> Any:
        if value is not None:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("embedding_endpoint_requires_credential_free_url")
        return value


class ProjectServices(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["chem_compute.project_services.v1"] = "chem_compute.project_services.v1"
    artifacts: Literal["local", "minio", "mirror"] = "local"
    retrieval: Literal["local", "qdrant", "compare"] = "local"
    cache: Literal["off", "redis"] = "off"
    minio_profile: str = "default"
    qdrant_profile: str = "default"
    redis_profile: str = "default"
    embedding: EmbeddingSettings | None = None
    cache_ttl_seconds: int = Field(default=60, ge=1, le=3600)
    # Selected immutable search generation, not a second task authority.
    index_id: str | None = Field(default=None, pattern=r"^index\.[0-9a-f]{64}$")


class SearchRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    vector_id: str = Field(min_length=1)
    source_ref: str = Field(min_length=1)
    text: str = ""
    embedding: list[float] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("embedding")
    @classmethod
    def finite_vector(cls, values: list[float]) -> list[float]:
        if any(not math.isfinite(x) for x in values):
            raise ValueError("embedding_requires_finite_numbers")
        if values and not any(values):
            raise ValueError("cosine_embedding_must_be_nonzero")
        return values


class SearchSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["chem_compute.search_snapshot.v1"] = "chem_compute.search_snapshot.v1"
    records: list[SearchRecord] = Field(min_length=1, max_length=100000)
    embedding: EmbeddingSettings | None = None

    @model_validator(mode="after")
    def consistent_vectors(self) -> Any:
        if len({x.vector_id for x in self.records}) != len(self.records):
            raise ValueError("duplicate_search_record_id")
        for record in self.records:
            if record.embedding and (
                self.embedding is None or len(record.embedding) != self.embedding.dimension
            ):
                raise ValueError("embedding_identity_or_dimension_mismatch")
        return self
