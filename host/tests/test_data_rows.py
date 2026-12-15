import asyncio
import unittest

from agent.checkers import check_spec
from agent.sheet_contracts import add_data_row_requirements


class FakeVM:
    def __init__(self, rows):
        self.rows = rows

    async def call(self, name, **kw):
        if name == "path_info":
            return {"exists": True, "is_dir": False, "size": 1}
        if name == "xlsx_read":
            return {"sheets": ["Sales", "Totals"], "sheet": "Totals", "rows": self.rows, "truncated": False}
        raise KeyError(name)


def sg(instruction="Add sheet Totals with header Region, Revenue and one row per region."):
    return {"id": 0, "capability": "sheet", "instruction": instruction, "expected_output": "Totals filled",
            "check_spec": {"checks": [{"kind": "xlsx_sheet_exists", "path": "w/s.xlsx", "sheet": "Totals"}]}}


class DataRows(unittest.TestCase):
    def run_check(self, rows):
        spec = {"checks": [{"kind": "xlsx_has_data_rows", "path": "w/s.xlsx", "sheet": "Totals"}]}
        return asyncio.run(check_spec(FakeVM(rows), spec, capability="sheet"))

    def test_header_only_fails(self):          # s06 regression
        r = self.run_check([["Region", "Revenue"]])
        self.assertEqual(r["status"], "fail")
        self.assertIn("no data rows", r["evidence"])

    def test_with_data_passes(self):
        self.assertEqual(self.run_check([["Region", "Revenue"], ["East", 211]])["status"], "pass")

    def test_requirement_added_once(self):
        g = sg()
        self.assertEqual(len(add_data_row_requirements(g)), 1)
        self.assertEqual(add_data_row_requirements(g), [])

    def test_empty_sheet_request_exempt(self):
        self.assertEqual(add_data_row_requirements(sg("Create an empty sheet Totals.")), [])

    def test_cell_level_check_exempt(self):
        g = sg()
        g["check_spec"]["checks"].append({"kind": "xlsx_cell_equals", "path": "w/s.xlsx", "sheet": "Totals",
                                          "cell": "A1", "value": 1})
        self.assertEqual(add_data_row_requirements(g), [])