"""Literature ingestion package."""

from chem_compute_lit.crossref import CrossrefDryRunAdapter, CrossrefDryRunResult, DryRunRequest

__all__ = ["CrossrefDryRunAdapter", "CrossrefDryRunResult", "DryRunRequest", "__version__"]
__version__ = "0.1.0"
