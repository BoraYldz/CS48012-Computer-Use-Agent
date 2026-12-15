import unittest

from agent.checkers import CheckAssertion
from agent.graph import PlannedSubgoal, PlannerAssertion

ORCH = {"expected_files", "snapshot_error", "preserved_files", "preserved_sheets", "expected_ops", "allowed_paths"}


class PlannerSchema(unittest.TestCase):
    def test_no_orchestrator_fields_for_the_planner(self):
        self.assertFalse(ORCH & set(PlannerAssertion.model_fields))
        self.assertTrue(set(PlannerAssertion.model_fields) <= set(CheckAssertion.model_fields))

    def test_dump_is_a_valid_full_assertion(self):
        sg = PlannedSubgoal(capability="sheet", instruction="x", expected_output="y", check_spec={
            "checks": [{"kind": "xlsx_sheet_exists", "path": "a.xlsx", "sheet": "S"}], "rationale": "r"})
        CheckAssertion.model_validate(sg.model_dump()["check_spec"]["checks"][0])