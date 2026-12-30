"""兼容入口；实际能力已统一封装到 skill_bridge。"""

from skill_bridge import (  # noqa: F401
    cases_to_dataframe,
    count_test_case_document,
    coverage_report,
    to_excel_bytes,
    to_coverage_csv_bytes,
    to_xmind_bytes,
    requirement_coverage_table,
    validate_test_case_document,
)
