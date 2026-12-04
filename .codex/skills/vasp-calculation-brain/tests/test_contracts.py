import json
import unittest

from vasp_brain.errors import ContractError
from vasp_brain.model import (
    CalculationPlan,
    Evidence,
    ParameterRecommendation,
    RunFeedback,
    StepSpec,
)


class ContractTests(unittest.TestCase):
    def test_calculation_plan_round_trip(self):
        plan = CalculationPlan(
            plan_id="p1",
            objective="compare two structures",
            workflow="relax_static",
            steps=[StepSpec(step_id="relax", parameters=[ParameterRecommendation(name="ENCUT", value=520, role="cutoff", basis="proposed")])],
            blocking_unknowns=["VASP version"],
        )
        restored = CalculationPlan.from_dict(json.loads(json.dumps(plan.to_dict())))
        self.assertEqual(restored, plan)

    def test_missing_required_field_is_not_defaulted(self):
        with self.assertRaises(ContractError):
            RunFeedback.from_dict({"execution": {}})

    def test_evidence_validation(self):
        evidence = Evidence(evidence_id="e1", claim="claim", source_id="s1", source_type="official")
        self.assertEqual(evidence.validate(), [])


if __name__ == "__main__":
    unittest.main()
