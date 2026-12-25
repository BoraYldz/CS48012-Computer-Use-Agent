from __future__ import annotations

import inspect
import unittest

from pydantic import TypeAdapter, ValidationError

from agent.local_runtime import LocalVM
from agent.plan_gates import neutralize_contradictory_checks
from agent.planner_schema import PlannerAssertion
from agent.checkers import check_spec
from agent.plan_gates import ground_free_text_checks
from unittest.mock import AsyncMock
from agent.runtime import VM
from agent.plan_validation import normalize_sheet_checks, scope_sort_checks
from agent.sheet_contracts import add_summary_aggregate_checks


def _plan(*checks):
    return [{"id": 0, "check_spec": {"checks": list(checks)}}]


class PlanHardeningTest(unittest.TestCase):
    def test_unused_field_rejected(self):
        with self.assertRaises(ValidationError):
            TypeAdapter(PlannerAssertion).validate_python(
                {"kind": "path_exists", "path": "a", "column": "x"})

    def test_contradiction_becomes_unknown(self):
        plan = _plan({"kind": "directory_empty", "path": "d"},
                     {"kind": "directory_contains_files", "path": "d/"})
        self.assertTrue(neutralize_contradictory_checks(plan))
        self.assertEqual(plan[0]["check_spec"]["checks"], [])

    def test_consistent_plan_untouched(self):
        plan = _plan({"kind": "xlsx_data_row_count", "path": "a.xlsx", "count": 5},
                     {"kind": "xlsx_data_row_count", "path": "a.xlsx", "count": 5.0})
        self.assertEqual(neutralize_contradictory_checks(plan), [])

    def test_xlsx_write_is_non_destructive_by_default(self):
        default = inspect.signature(LocalVM.xlsx_write).parameters["replace_sheet"].default
        self.assertFalse(default)

class _FakeVM:
    def __init__(self, content: str):
        self.content = content

    async def call(self, name, **args):
        return {"exists": True, "is_dir": False} if name == "path_info" else self.content


class NonEmptyTest(unittest.IsolatedAsyncioTestCase):
    async def test_downgraded_text_check_rejects_empty_file(self):
        plan = _plan({"kind": "text_contains", "path": "a.txt", "text": "invented"})
        ground_free_text_checks("write a summary to a.txt", plan)
        spec = plan[0]["check_spec"]
        self.assertEqual((await check_spec(_FakeVM(""), spec))["status"], "fail")
        self.assertEqual((await check_spec(_FakeVM("x"), spec))["status"], "pass")

class VmGateDefaultTest(unittest.IsolatedAsyncioTestCase):
    async def test_xlsx_write_asks_only_when_replacing(self):
        vm = VM()
        vm._sheet_rows = AsyncMock(return_value=3)
        args = {"path": "a.xlsx", "sheet": "S"}
        self.assertEqual(await vm._destruction("xlsx_write", args), (None, None))
        summary, _ = await vm._destruction("xlsx_write", {**args, "replace_sheet": True})
        self.assertIsNotNone(summary)
        vm._sheet_rows = AsyncMock(return_value=0)
        self.assertEqual(await vm._destruction("xlsx_write", args), (None, ("a.xlsx", "S")))

class GroundingTest(unittest.TestCase):
    def _run(self, goal, *checks):
        plan = [{"id": 0, "capability": "sheet", "instruction": goal, "check_spec": {"checks": list(checks)}}]
        normalize_sheet_checks(goal, plan)
        return plan[0]["check_spec"]["checks"]

    def test_row_label_is_not_a_cell(self):
        out = self._run("In p.xlsx set the price of Coffee to 25.",
                        {"kind": "xlsx_cell_equals", "path": "p.xlsx", "cell": "Coffee", "value": 25})
        self.assertEqual([c["kind"] for c in out], ["xlsx_values_present"])

    def test_invented_values_dropped(self):
        out = self._run("Put rows over 100 into sheet Big of o.xlsx.",
                        {"kind": "xlsx_sheet_exists", "path": "o.xlsx", "sheet": "Big"},
                        {"kind": "xlsx_values_present", "path": "o.xlsx", "sheet": "Big", "values": [150]},
                        {"kind": "xlsx_sheet_exists", "path": "o.xlsx", "sheet": "Sheet1"})
        self.assertEqual([(c["kind"], c["sheet"]) for c in out], [("xlsx_sheet_exists", "Big")])

    def test_downgraded_invented_value_dropped(self):
        out = self._run("Put rows over 100 into sheet Big of o.xlsx.",
                        {"kind": "xlsx_cell_equals", "path": "o.xlsx", "sheet": "Big", "cell": "A2", "value": 150})
        self.assertEqual(out, [])

    def test_new_column_needs_more_than_sheet_exists(self):
        out = self._run("On sheet Tasks of t.xlsx add a column with the header 'Done'.",
                        {"kind": "xlsx_sheet_exists", "path": "t.xlsx", "sheet": "Tasks"})
        self.assertEqual(out[-1]["values"], ["Done"])

    def test_sort_checks_follow_their_move(self):
        move = {"kind": "files_moved_by_extension", "source_dir": "in", "destination_dir": "out/Data", "extension": ".csv"}
        plan = [{"id": 0, "check_spec": {"checks": [{"kind": "directory_empty", "path": "in"}, move]}},
                {"id": 1, "check_spec": {"checks": []}}]
        scope_sort_checks(plan, [{"subgoal_id": "1", **{k: v for k, v in move.items() if k != "kind"}}])
        self.assertEqual([c["kind"] for c in plan[0]["check_spec"]["checks"]], ["path_exists"])
        self.assertEqual([c["kind"] for c in plan[1]["check_spec"]["checks"]],
                         ["files_moved_by_extension", "directory_empty"])

class _SheetVM:
    async def call(self, name, **args):
        if name == "path_info":
            return {"exists": True, "is_dir": False}
        if name == "xlsx_aggregate":
            return {"value": {"sum": 30, "avg": 15}[args["op"]]}
        return {"sheets": ["Orders"], "rows": [["Id", "Price"], [1, 10]]}


class SummaryAggregateTest(unittest.IsolatedAsyncioTestCase):
    async def test_values_come_from_source(self):
        sg = {"id": 0, "instruction": "", "check_spec": {"checks": [
            {"kind": "xlsx_sheet_exists", "path": "a.xlsx", "sheet": "Report"}]}}
        await add_summary_aggregate_checks(_SheetVM(), sg, "Put the total and average of Price into sheet Report.")
        self.assertCountEqual(sg["check_spec"]["checks"][-1]["values"], [30, 15])