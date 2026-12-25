"""One compact schema per assertion kind, so the planner cannot emit fields a kind does not use."""
from __future__ import annotations

from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict

AggOp = Literal["sum", "avg", "min", "max", "count"]


class _Assertion(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PathExists(_Assertion):
    kind: Literal["path_exists"]
    path: str
    is_dir: bool | None = None


class PathOnly(_Assertion):
    kind: Literal["path_absent", "directory_empty", "directory_contains_files"]
    path: str


class FilesMoved(_Assertion):
    kind: Literal["files_moved_by_extension"]
    source_dir: str
    destination_dir: str
    extension: str


class FileOps(_Assertion):
    kind: Literal["file_ops"]
    op: Literal["move", "copy", "rename"]
    source_dir: str
    destination_dir: str | None = None
    extension: str | None = None
    recursive: bool = False
    rename_prefix: str | None = None
    rename_suffix: str | None = None


class NoFilesByExtension(_Assertion):
    kind: Literal["no_files_by_extension"]
    path: str
    extension: str
    recursive: bool = False


class TextCheck(_Assertion):
    kind: Literal["text_contains", "text_equals"]
    path: str
    text: str


class SheetExists(_Assertion):
    kind: Literal["xlsx_sheet_exists"]
    path: str
    sheet: str


class ValuesPresent(_Assertion):
    kind: Literal["xlsx_values_present"]
    path: str
    sheet: str | None = None
    values: list[Any]


class RowsPresent(_Assertion):
    kind: Literal["xlsx_rows_present"]
    path: str
    sheet: str | None = None
    rows: list[list[Any]]


class CellEquals(_Assertion):
    kind: Literal["xlsx_cell_equals"]
    path: str
    sheet: str | None = None
    cell: str
    value: str | int | float | bool
    tolerance: float = 0.005


class FormulaPresent(_Assertion):
    kind: Literal["xlsx_formula_present"]
    path: str
    sheet: str | None = None
    cell: str
    contains: str | None = None


class DataRowCount(_Assertion):
    kind: Literal["xlsx_data_row_count"]
    path: str
    sheet: str | None = None
    count: int


class GroupAggregate(_Assertion):
    kind: Literal["xlsx_group_aggregate_matches"]
    path: str
    sheet: str
    source_path: str
    source_sheet: str | None = None
    column: str
    group_by: str
    op: AggOp


class Aggregate(_Assertion):
    kind: Literal["xlsx_aggregate_matches"]
    path: str
    sheet: str | None = None
    cell: str
    source_path: str
    source_sheet: str | None = None
    column: str
    op: AggOp
    tolerance: float = 0.005


PlannerAssertion = Union[
    PathExists, PathOnly, FilesMoved, FileOps, NoFilesByExtension, TextCheck,
    SheetExists, ValuesPresent, RowsPresent, CellEquals, FormulaPresent,
    DataRowCount, GroupAggregate, Aggregate,
]