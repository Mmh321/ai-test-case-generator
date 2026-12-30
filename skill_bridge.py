"""桥接 test-case-xmind skill 的校验和导出能力。"""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter, defaultdict
from io import StringIO
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent
SKILL_SCRIPTS_DIR = PROJECT_ROOT / "skill" / "scripts"

# skill 脚本之间使用顶层模块名互相导入，因此先把脚本目录加入 sys.path。
sys.path.insert(0, str(SKILL_SCRIPTS_DIR))

from validate_cases import validate  # noqa: E402
from export_xmind import write_xmind  # noqa: E402
from export_excel import TestCaseExcelGenerator  # noqa: E402


def validate_test_case_document(data: dict) -> list[str]:
    """按 test-case-xmind skill 规则和需求覆盖扩展规则校验结构化用例。"""
    errors = validate(data)

    requirements = data.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        errors.append("$.requirements: required non-empty array")
        return errors

    seen_requirement_ids = set()

    for index, requirement in enumerate(requirements):
        path = f"$.requirements[{index}]"

        if not isinstance(requirement, dict):
            errors.append(f"{path}: requirement must be an object")
            continue

        requirement_id = requirement.get("id")
        requirement_text = requirement.get("text")

        if not isinstance(requirement_id, str) or not requirement_id.strip():
            errors.append(f"{path}.id: required non-empty string")
        elif requirement_id in seen_requirement_ids:
            errors.append(f"{path}.id: duplicate requirement id: {requirement_id}")
        else:
            seen_requirement_ids.add(requirement_id)

        if not isinstance(requirement_text, str) or not requirement_text.strip():
            errors.append(f"{path}.text: required non-empty string")

    valid_requirement_ids = seen_requirement_ids

    for module_index, module in enumerate(data.get("modules", [])):
        if not isinstance(module, dict):
            continue

        for case_index, case in enumerate(module.get("cases", [])):
            if not isinstance(case, dict):
                continue

            path = f"$.modules[{module_index}].cases[{case_index}]"
            requirement_ids = case.get("requirement_ids")

            if not isinstance(requirement_ids, list) or not requirement_ids:
                errors.append(f"{path}.requirement_ids: required non-empty array")
                continue

            for ref_index, requirement_id in enumerate(requirement_ids):
                if not isinstance(requirement_id, str) or not requirement_id.strip():
                    errors.append(f"{path}.requirement_ids[{ref_index}]: required non-empty string")
                elif requirement_id not in valid_requirement_ids:
                    errors.append(
                        f"{path}.requirement_ids[{ref_index}]: unknown requirement id: {requirement_id}"
                    )

    return errors


def validate_test_points(data: dict) -> list[str]:
    """校验测试点分析结果是否符合「测试点」skill 规范。"""
    errors: list[str] = []
    import re

    # 编号格式：优先级前缀+三位序号（来自 skill validate_output.py 的 ID_PATTERN）
    id_pattern = re.compile(r"^P[0-3]-\d{3}$")
    # 禁用项：网页地址、路由、接口路径、内部错误码（来自 skill validate_output.py）
    forbidden_patterns = (
        ("网页地址", re.compile(r"https?://\S+")),
        ("路由片段", re.compile(r"#/[A-Za-z0-9_\-/?=&]+")),
        ("接口路径", re.compile(r"/api/", re.IGNORECASE)),
        ("内部错误码", re.compile(r"\b[A-Z]{3,}_[A-Z0-9_]{2,}\b")),
    )

    if not isinstance(data.get("title"), str) or not data.get("title"):
        errors.append("缺少 title")

    requirements = data.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        errors.append("缺少非空的 requirements 数组")

    test_points = data.get("test_points")
    if not isinstance(test_points, list) or not test_points:
        errors.append("缺少非空的 test_points 数组")
        return errors

    req_ids = {r.get("id") for r in requirements} if isinstance(requirements, list) else set()
    seen_point_ids: set[str] = set()
    valid_priorities = {"P0", "P1", "P2", "P3"}
    per_priority_seq: dict[str, list[str]] = {}

    for index, point in enumerate(test_points, start=1):
        label = f"测试点 {index}"

        point_id = point.get("id")
        if not isinstance(point_id, str) or not id_pattern.fullmatch(point_id):
            errors.append(
                f"{label} 的 id 格式必须是 P0-001（优先级前缀+三位序号），实际是 {point_id}"
            )
        elif point_id in seen_point_ids:
            errors.append(f"{label} 的 id {point_id} 重复")
        else:
            seen_point_ids.add(point_id)
            per_priority_seq.setdefault(point_id.split("-")[0], []).append(point_id)

        refs = point.get("requirement_ids")
        if not isinstance(refs, list) or not refs:
            errors.append(f"{label} 缺少 requirement_ids")
        else:
            for ref in refs:
                if ref not in req_ids:
                    errors.append(f"{label} 引用了不存在的需求 {ref}")

        if not isinstance(point.get("module"), str) or not point.get("module"):
            errors.append(f"{label} 缺少 module")

        if not isinstance(point.get("description"), str) or not point.get("description"):
            errors.append(f"{label} 缺少 description")

        if not isinstance(point.get("expected"), str) or not point.get("expected"):
            errors.append(f"{label} 缺少 expected（预期业务结果）")

        priority = point.get("priority")
        if priority not in valid_priorities:
            errors.append(
                f"{label} 的 priority 必须是 P0/P1/P2/P3 之一，实际是 {priority}"
            )
        elif isinstance(point_id, str) and id_pattern.fullmatch(point_id):
            if point_id.split("-")[0] != priority:
                errors.append(
                    f"{label} 的 id 前缀（{point_id.split('-')[0]}）与 priority（{priority}）不一致"
                )

        # 禁用项扫描：skill 质量红线，测试点内容禁止出现代码字段
        content = f"{point.get('description', '')} {point.get('expected', '')} {point.get('module', '')}"
        for name, pattern in forbidden_patterns:
            if pattern.search(content):
                errors.append(f"{label} 出现疑似{name}（skill 禁止输出代码字段）")

    # 同一优先级内序号必须从 001 开始连续递增
    for prefix, ids in per_priority_seq.items():
        for seq_index, pid in enumerate(sorted(ids), start=1):
            expected_id = f"{prefix}-{seq_index:03d}"
            if pid != expected_id:
                errors.append(
                    f"{prefix} 分组序号应连续：期望 {expected_id}，实际 {pid}"
                )

    # 「需要确认」要求：文档没写明的规则必须标注，不能编造（skill 完成标准）
    coverage_gaps = data.get("coverage_gaps")
    gaps_text = json.dumps(coverage_gaps, ensure_ascii=False) if coverage_gaps else ""
    if "需要确认" not in gaps_text and "待确认" not in gaps_text and "无待确认项" not in gaps_text:
        errors.append(
            'coverage_gaps 必须包含待确认说明：有不确定规则时写「需要确认」，完全清晰时写「无待确认项」'
        )

    return errors


def test_points_coverage(data: dict) -> dict:
    """统计测试点对需求项的覆盖情况，供审核页面展示。"""
    requirements = data.get("requirements", [])
    test_points = data.get("test_points", [])

    covered_ids: set[str] = set()
    invalid_refs: list[str] = []
    priority_count = {"P0": 0, "P1": 0, "P2": 0, "P3": 0}
    module_count: dict[str, int] = {}

    req_ids = {r.get("id") for r in requirements}

    for point in test_points:
        refs = point.get("requirement_ids", [])
        for ref in refs:
            if ref in req_ids:
                covered_ids.add(ref)
            else:
                invalid_refs.append(f"{point.get('id', '?')} → {ref}")

        priority = point.get("priority", "")
        if priority in priority_count:
            priority_count[priority] += 1

        module = point.get("module", "未分类")
        module_count[module] = module_count.get(module, 0) + 1

    uncovered = [
        req for req in requirements if req.get("id") not in covered_ids
    ]
    coverage_rate = len(covered_ids) / len(requirements) if requirements else 0.0

    return {
        "total_requirements": len(requirements),
        "total_points": len(test_points),
        "covered_requirements": len(covered_ids),
        "uncovered_requirements": len(uncovered),
        "uncovered_list": uncovered,
        "invalid_refs": invalid_refs,
        "coverage_rate": coverage_rate,
        "priority_count": priority_count,
        "module_count": module_count,
        "coverage_gaps": data.get("coverage_gaps", []),
    }


def validate_cases_matrix(data: dict, valid_point_ids: set[str] | None = None) -> list[str]:
    """
    校验第二步生成的用例是否符合测试点 skill 的用例矩阵规范。
    在 test-case-xmind 基础校验之上，额外检查矩阵字段。
    valid_point_ids 传入审核通过的测试点 id 集合，用于校验关联引用。
    """
    errors: list[str] = []
    valid_priorities = {"P0", "P1", "P2", "P3"}
    valid_types = {"正向", "反向", "边界", "异常", "状态", "权限"}

    linked_point_ids: set[str] = set()

    for module in data.get("modules", []):
        for index, case in enumerate(module.get("cases", []), start=1):
            label = f"用例 {index}（{module.get('name', '')}）"

            point_refs = case.get("test_point_ids")
            if not isinstance(point_refs, list) or not point_refs:
                errors.append(f"{label} 缺少 test_point_ids（关联测试点）")
            else:
                for ref in point_refs:
                    linked_point_ids.add(ref)
                    if valid_point_ids is not None and ref not in valid_point_ids:
                        errors.append(f"{label} 关联了不存在的测试点 {ref}")

            if not isinstance(case.get("role_state"), str) or not case.get("role_state"):
                errors.append(f"{label} 缺少 role_state（角色/状态）")

            if case.get("priority") not in valid_priorities:
                errors.append(f"{label} 的 priority 必须是 P0/P1/P2/P3 之一")

            if case.get("type") not in valid_types:
                errors.append(f"{label} 的 type 必须是 正向/反向/边界/异常/状态/权限 之一")

    # 检查是否有测试点没有被任何用例关联（漏生成）
    if valid_point_ids:
        missing = valid_point_ids - linked_point_ids
        if missing:
            errors.append(
                "以下测试点没有生成任何用例：" + "、".join(sorted(missing))
            )

    return errors


def count_test_case_document(data: dict) -> dict[str, int]:
    """统计模块、用例和步骤数量。"""
    modules = data.get("modules", [])
    cases = [case for module in modules for case in module.get("cases", [])]
    steps = [step for case in cases for step in case.get("steps", [])]

    return {
        "modules": len(modules),
        "cases": len(cases),
        "steps": len(steps),
    }


def cases_to_dataframe(data: dict) -> pd.DataFrame:
    """把 skill 结构转换成页面表格。"""
    rows = []

    for module in data.get("modules", []):
        module_name = module.get("name", "")

        for case in module.get("cases", []):
            actions = []
            expected_results = []

            for index, step in enumerate(case.get("steps", []), start=1):
                actions.append(f"{index}. {step.get('action', '')}")
                expected_results.append(f"{index}. {step.get('expected', '')}")

            rows.append(
                {
                    "模块": module_name,
                    "关联需求": "、".join(case.get("requirement_ids", [])),
                    "关联测试点": "、".join(case.get("test_point_ids", [])),
                    "用例标题": case.get("title", ""),
                    "前置条件": case.get("precondition", ""),
                    "角色/状态": case.get("role_state", ""),
                    "优先级": case.get("priority", ""),
                    "类型": case.get("type", ""),
                    "测试步骤": "\n".join(actions),
                    "预期结果": "\n".join(expected_results),
                }
            )

    columns = [
        "模块",
        "关联需求",
        "关联测试点",
        "用例标题",
        "前置条件",
        "角色/状态",
        "优先级",
        "类型",
        "测试步骤",
        "预期结果",
    ]
    return pd.DataFrame(rows, columns=columns)


def _case_text(case: dict) -> str:
    """拼接用例文本，用于轻量级场景类型统计。"""
    parts = [case.get("title", ""), case.get("precondition", "")]

    for step in case.get("steps", []):
        parts.append(step.get("action", ""))
        parts.append(step.get("expected", ""))

    return " ".join(str(part) for part in parts)


def coverage_report(data: dict) -> dict:
    """统计需求覆盖率、未覆盖需求、无效引用和基础场景分布。"""
    requirements = [
        requirement
        for requirement in data.get("requirements", [])
        if isinstance(requirement, dict)
    ]
    document_requirement_ids = [
        str(requirement.get("id", ""))
        for requirement in requirements
        if str(requirement.get("id", "")).strip()
    ]

    references = defaultdict(list)
    missing_reference_cases = []
    titles = []
    positive_count = 0
    negative_count = 0
    boundary_count = 0

    positive_keywords = (
        "成功", "通过", "正常", "有效", "合法", "允许", "跳转", "可用",
    )
    negative_keywords = (
        "失败", "错误", "无效", "不存在", "锁定", "禁止", "不能", "无法",
        "超时", "拒绝", "异常", "为空", "必填", "超过", "越权", "重复提交",
        "冲突", "过期",
    )
    boundary_keywords = (
        "边界", "最大", "最小", "少于", "小于", "大于", "等于", "上限",
        "下限", "临界", "长度", "为空", "空值", "首条", "末条", "第一次",
        "最后一次", "超限", "满页", "空页",
    )

    for module_index, module in enumerate(data.get("modules", [])):
        module_name = module.get("name", "未命名模块")

        for case_index, case in enumerate(module.get("cases", [])):
            if not isinstance(case, dict):
                continue

            case_title = str(case.get("title", ""))
            titles.append(case_title)
            text = _case_text(case)
            display_path = f"{module_name} / {case_title or '未命名用例'}"

            case_requirement_ids = case.get("requirement_ids", [])
            if not isinstance(case_requirement_ids, list) or not case_requirement_ids:
                missing_reference_cases.append(display_path)
            else:
                for requirement_id in case_requirement_ids:
                    references[str(requirement_id)].append(case_title)

            if any(keyword in text for keyword in positive_keywords):
                positive_count += 1
            if any(keyword in text for keyword in negative_keywords):
                negative_count += 1
            if any(keyword in text for keyword in boundary_keywords):
                boundary_count += 1

    covered_ids = {
        key for key in references if key in set(document_requirement_ids)
    }

    requirement_rows = []
    for requirement in requirements:
        requirement_id = str(requirement.get("id", ""))
        referenced_titles = references.get(requirement_id, [])
        requirement_rows.append(
            {
                "需求ID": requirement_id,
                "需求描述": requirement.get("text", ""),
                "状态": "已覆盖" if referenced_titles else "未覆盖",
                "引用用例数": len(referenced_titles),
                "引用用例": "、".join(referenced_titles),
            }
        )

    total_requirements = len(document_requirement_ids)
    covered_requirements = len(covered_ids)
    duplicate_title_count = sum(
        count - 1 for count in Counter(titles).values() if count > 1
    )

    invalid_reference_rows = []
    seen_invalid_paths = set()
    for module_index, module in enumerate(data.get("modules", [])):
        module_name = module.get("name", "未命名模块")

        for case in module.get("cases", []):
            if not isinstance(case, dict):
                continue

            case_title = str(case.get("title", ""))
            path = f"{module_name} / {case_title or '未命名用例'}"

            for requirement_id in case.get("requirement_ids", []):
                requirement_id = str(requirement_id)
                if (
                    requirement_id not in document_requirement_ids
                    and path not in seen_invalid_paths
                ):
                    invalid_reference_rows.append(
                        {
                            "用例路径": path,
                            "无效需求ID": requirement_id,
                        }
                    )
                    seen_invalid_paths.add(path)

    return {
        "total_requirements": total_requirements,
        "covered_requirements": covered_requirements,
        "uncovered_requirements": total_requirements - covered_requirements,
        "coverage_rate": covered_requirements / total_requirements if total_requirements else 0,
        "missing_reference_cases": missing_reference_cases,
        "invalid_reference_count": len(invalid_reference_rows),
        "positive_count": positive_count,
        "negative_count": negative_count,
        "boundary_count": boundary_count,
        "duplicate_title_count": duplicate_title_count,
        "requirement_table": pd.DataFrame(
            requirement_rows,
            columns=["需求ID", "需求描述", "状态", "引用用例数", "引用用例"],
        ),
        "invalid_reference_table": pd.DataFrame(
            invalid_reference_rows,
            columns=["用例路径", "无效需求ID"],
        ),
    }


def requirement_coverage_table(data: dict) -> pd.DataFrame:
    """返回需求项覆盖明细表。"""
    return coverage_report(data)["requirement_table"]


def to_coverage_csv_bytes(data: dict) -> bytes:
    """导出需求覆盖明细 CSV，使用 UTF-8 BOM 保证 Excel 打开中文不乱码。"""
    dataframe = requirement_coverage_table(data)
    output = StringIO()
    dataframe.to_csv(output, index=False, encoding="utf-8-sig")
    return output.getvalue().encode("utf-8")


def _write_temp_file(suffix: str, writer) -> bytes:
    """写入临时文件并读取字节流，供 Streamlit 下载组件使用。"""
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp_file:
            temp_path = Path(temp_file.name)

        writer(temp_path)
        return temp_path.read_bytes()

    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()


def to_xmind_bytes(data: dict) -> bytes:
    """导出符合 test-case-xmind skill 的 .xmind 文件字节流。"""
    return _write_temp_file(".xmind", lambda path: write_xmind(data, path))


def to_excel_bytes(data: dict) -> bytes:
    """导出 test-case-xmind skill 的标准 Excel 文件字节流。"""
    return _write_temp_file(
        ".xlsx",
        lambda path: TestCaseExcelGenerator().generate_from_json(data, path),
    )
