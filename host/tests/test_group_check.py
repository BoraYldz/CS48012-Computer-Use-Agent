import asyncio
import unittest

from langchain_core.tools import StructuredTool

from agent.graph import _strict_args
from agent.sheet_contracts import add_group_aggregate_check

SALES = [["Region", "Revenue"], ["North", 120.5], ["East", 200.25]]


class FakeVM:
    def __init__(self, sheets):
        self.sheets = sheets

    async def call(self, name, **kw):
        if name == "path_info":
            return {"exists": True, "is_dir": False}
        if name == "xlsx_read":
            sheet = kw.get("sheet") or next(iter(self.sheets))
            return {"sheets": list(self.sheets), "sheet": sheet, "rows": self.sheets[sheet][:kw.get("max_rows", 100)]}
        raise KeyError(name)


def sg():
    return {"id": 0, "capability": "sheet", "instruction": "Add sheet Totals with header Region, Revenue, total revenue per region.",
            "expected_output": "x", "check_spec": {"checks": [
                {"kind": "xlsx_sheet_exists", "path": "w.xlsx", "sheet": "Totals"}]}}


class GroupCheck(unittest.TestCase):
    def test_adds_recompute_check_from_real_header(self):      # s06 regression
        g = sg()
        ev = asyncio.run(add_group_aggregate_check(FakeVM({"Sales": SALES}), g, "total revenue per region, header Region, Revenue"))
        self.assertEqual(len(ev), 1)
        added = g["check_spec"]["checks"][-1]
        self.assertEqual((added["kind"], added["source_sheet"], added["group_by"], added["column"], added["op"]),
                         ("xlsx_group_aggregate_matches", "Sales", "Region", "Revenue", "sum"))
        self.assertEqual(asyncio.run(add_group_aggregate_check(FakeVM({"Sales": SALES}), g, "total revenue per region")), [])

    def test_no_guess_without_aggregate_word(self):
        g = sg()
        g["instruction"] = "Add sheet Totals with header Region, Revenue."
        self.assertEqual(asyncio.run(add_group_aggregate_check(FakeVM({"Sales": SALES}), g, "")), [])

    def test_unknown_argument_is_rejected(self):
        tool = StructuredTool.from_function(func=lambda path, limit=5: "ok", name="xlsx_query", description="d")
        out = asyncio.run(_strict_args(tool).ainvoke({"path": "a", "group_by": "Region", "op": "sum"}))
        self.assertIn("unknown argument", out)
        self.assertIn("group_by", out)
        self.assertEqual(asyncio.run(_strict_args(tool).ainvoke({"path": "a"})), "ok")


if __name__ == "__main__":
    unittest.main()