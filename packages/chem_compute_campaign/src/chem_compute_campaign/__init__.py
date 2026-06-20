"""Cross-engine campaign planner."""

from chem_compute_campaign.campaign_plan import (
    build_campaign_plan_cli_payload,
    build_campaign_spec_validation_cli_payload,
)
from chem_compute_campaign.cli_dry_run import (
    build_campaign_dry_run_cli_payload,
    build_campaign_dry_run_cli_payload_from_spec,
)
from chem_compute_campaign.dry_run import (
    CampaignDryRunReceipt,
    CampaignDryRunSpec,
    orchestrate_campaign_dry_run,
)

__all__ = [
    "CampaignDryRunReceipt",
    "CampaignDryRunSpec",
    "__version__",
    "build_campaign_dry_run_cli_payload",
    "build_campaign_dry_run_cli_payload_from_spec",
    "build_campaign_plan_cli_payload",
    "build_campaign_spec_validation_cli_payload",
    "orchestrate_campaign_dry_run",
]
__version__ = "0.1.0"
