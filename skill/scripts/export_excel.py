#!/usr/bin/env python3
"""Export structured test cases to an Excel workbook."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from validate_cases import validate


_NUMBER_PREFIX = re.compile(r"^\d+\.\s*")


def _strip_leading_number(text: str) -> str:
    return _NUMBER_PREFIX.sub("", text.strip())


def format_numbered_lines(items: list[str]) -> str:
    """Join items as numbered lines, e.g. '1. 步骤执行成功'."""
    lines: list[str] = []
    for index, item in enumerate(items, start=1):
        content = _strip_leading_number(item)
        lines.append(f"{index}. {content}")
    return "\n".join(lines)


class TestCaseExcelGenerator:
    """Generate a styled Excel workbook from cases.json."""

    def __init__(self) -> None:
        self.wb = Workbook()
        self.ws = self.wb.active
        self.ws.title = "Function_case"
        self.styles = self._define_styles()
        self.headers = self._define_headers()

    def _define_styles(self) -> dict[str, Any]:
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )
        return {
            "header_font": Font(bold=True, color="000000", size=14),
            "header_fill": PatternFill(start_color="A5B6CA", end_color="A5B6CA", fill_type="solid"),
            "header_alignment": Alignment(horizontal="center", vertical="center", wrap_text=True),
            "column_header_font": Font(bold=True),
            "column_header_alignment": Alignment(horizontal="center", vertical="center"),
            "data_alignment": Alignment(horizontal="left", vertical="center", wrap_text=True),
            "data_border": thin_border,
        }

    def _define_headers(self) -> list[tuple[str, int]]:
        return [
            ("用例ID", 18),
            ("测试项", 20),
            ("测试子项", 28),
            ("前置条件", 35),
            ("测试步骤", 40),
            ("预期结果", 40),
            ("实际结果", 13),
            ("测试结果", 9),
            ("回归结果", 9),
            ("优先级", 8),
            ("缺陷ID", 8),
            ("备注", 8),
        ]

    def _setup_data_validations(self) -> None:
        dv_test_result = DataValidation(
            type="list",
            formula1='"未测试,已通过,不通过,暂待定,N/A"',
            allow_blank=True,
        )
        self.ws.add_data_validation(dv_test_result)
        dv_test_result.add("H3:H10000")
        dv_test_result.add("I3:I10000")

        dv_priority = DataValidation(
            type="list",
            formula1='"P0(紧急),P1(高),P2(中),P3(低)"',
            allow_blank=False,
        )
        self.ws.add_data_validation(dv_priority)
        dv_priority.add("J3:J10000")

    def _setup_conditional_formatting(self) -> None:
        color_rules = {
            "未测试": "FFFFFF",
            "已通过": "83BA48",
            "不通过": "BA2217",
            "暂待定": "F09B59",
            "N/A": "C0C0C0",
        }

        for test_result, color in color_rules.items():
            rule = CellIsRule(
                operator="equal",
                formula=[f'"{test_result}"'],
                stopIfTrue=True,
                fill=PatternFill(start_color=color, end_color=color, fill_type="solid"),
            )
            self.ws.conditional_formatting.add("H3:H10000", rule)
            self.ws.conditional_formatting.add("I3:I10000", rule)

    def _process_module(self, module_data: dict[str, Any], start_row: int, global_case_index: int) -> tuple[int, int]:
        module_name = module_data["name"]
        cases = module_data["cases"]

        self.ws.merge_cells(f"B{start_row}:L{start_row}")

        title_cell = self.ws.cell(row=start_row, column=1, value="功能模块")
        title_cell.font = self.styles["header_font"]
        title_cell.fill = self.styles["header_fill"]
        title_cell.alignment = self.styles["header_alignment"]
        title_cell.border = self.styles["data_border"]

        module_cell = self.ws.cell(row=start_row, column=2, value=module_name)
        module_cell.font = self.styles["header_font"]
        module_cell.alignment = self.styles["data_alignment"]
        module_cell.border = self.styles["data_border"]

        for col_num, (header, width) in enumerate(self.headers, 1):
            self.ws.column_dimensions[get_column_letter(col_num)].width = width
            cell = self.ws.cell(row=start_row + 1, column=col_num, value=header)
            cell.font = self.styles["column_header_font"]
            cell.alignment = self.styles["column_header_alignment"]
            cell.fill = self.styles["header_fill"]
            cell.border = self.styles["data_border"]

        current_case_index = global_case_index
        for offset, case in enumerate(cases):
            case_row = start_row + 2 + offset

            steps = [step for step in case.get("steps", []) if isinstance(step, dict)]
            actions = format_numbered_lines([step.get("action", "") for step in steps])
            expected_results = format_numbered_lines([step.get("expected", "") for step in steps])

            row_data = [
                f"TC-{current_case_index:03d}",
                module_name,
                case.get("title", ""),
                case.get("precondition", ""),
                actions,
                expected_results,
                "",
                "",
                "",
                "",
                "",
                "",
            ]

            for col_num, value in enumerate(row_data, 1):
                cell = self.ws.cell(row=case_row, column=col_num, value=value)
                cell.alignment = self.styles["data_alignment"]
                cell.border = self.styles["data_border"]

            current_case_index += 1

        next_row = start_row + len(cases) + 2
        return next_row, current_case_index

    def generate_from_json(self, data: dict[str, Any], output_path: Path) -> None:
        self._setup_data_validations()
        self._setup_conditional_formatting()

        current_row = 1
        global_case_index = 1

        for module in data["modules"]:
            if module.get("cases"):
                current_row, global_case_index = self._process_module(
                    module, current_row, global_case_index
                )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        self.wb.save(output_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export cases.json to .xlsx.")
    parser.add_argument("input", type=Path, help="Path to cases.json")
    parser.add_argument("--output", "-o", type=Path, required=True, help="Output .xlsx path")
    args = parser.parse_args()

    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"error: file not found: {args.input}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON: {exc}", file=sys.stderr)
        return 2

    errors = validate(data)
    if errors:
        print("Validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    generator = TestCaseExcelGenerator()
    generator.generate_from_json(data, args.output)

    case_count = sum(len(module["cases"]) for module in data["modules"])
    print(f"Wrote {args.output} ({case_count} case(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
