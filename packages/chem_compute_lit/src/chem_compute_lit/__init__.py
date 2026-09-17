"""Literature ingestion package."""

from chem_compute_lit.crossref import (
    CrossrefDryRunAdapter,
    CrossrefDryRunResult,
    CrossrefRecordedFixtureAdapter,
    CrossrefRecordedFixtureReplayResult,
    DryRunRequest,
)
from chem_compute_lit.source_quality import (
    SourceQualityGate,
    SourceQualityGateRequest,
    evaluate_source_quality_gate,
)
from chem_compute_lit.source_route import (
    SourceRoutePackage,
    SourceRouteRequest,
    build_source_route_package,
)

__all__ = [
    "CrossrefDryRunAdapter",
    "CrossrefDryRunResult",
    "CrossrefRecordedFixtureAdapter",
    "CrossrefRecordedFixtureReplayResult",
    "DryRunRequest",
    "SourceQualityGate",
    "SourceQualityGateRequest",
    "SourceRoutePackage",
    "SourceRouteRequest",
    "__version__",
    "build_source_route_package",
    "evaluate_source_quality_gate",
]
__version__ = "0.1.0"
