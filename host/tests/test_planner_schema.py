import unittest

from agent.checkers import CheckAssertion
from agent.graph import PlannedSubgoal, PlannerAssertion
from typing import get_args

ORCH = {"expected_files", "snapshot_error", "preserved_files", "preserved_sheets", "expected_ops", "allowed_paths"}


class PlannerSchema(unittest.TestCase):
    def test_no_orchestrator_fields_for_the_planner(self):
        for model in get_args(PlannerAssertion):
            self.assertFalse(ORCH & set(model.model_fields))
            self.assertTrue(set(model.model_fields) <= set(CheckAssertion.model_fields))

    def test_dump_is_a_valid_full_assertion(self):
        sg = PlannedSubgoal(capability="sheet", instruction="x", expected_output="y", check_spec={
            "checks": [{"kind": "xlsx_sheet_exists", "path": "a.xlsx", "sheet": "S"}], "rationale": "r"})
        CheckAssertion.model_validate(sg.model_dump()["check_spec"]["checks"][0])