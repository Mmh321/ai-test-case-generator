import importlib
import json
import os
import sys
from pathlib import Path

import streamlit as st

# 兼容 Streamlit 正在运行的旧进程：先刷新本地模块，再导入新版本。
for module_name in ("sample_data", "prompt", "llm", "skill_bridge"):
    if module_name in sys.modules:
        importlib.reload(sys.modules[module_name])

from llm import generate_cases_from_points, generate_test_cases, generate_test_points
from prd_parser import extract_functional_sections, parse_prd
from sample_data import SAMPLE_REQUIREMENT, SAMPLE_TITLE
from skill_bridge import (
    cases_to_dataframe,
    count_test_case_document,
    test_points_coverage,
    to_excel_bytes,
    to_coverage_csv_bytes,
    to_xmind_bytes,
    coverage_report,
    validate_test_case_document,
    validate_cases_matrix,
    validate_test_points,
)


st.set_page_config(
    page_title="AI 测试用例生成助手",
    page_icon="🧪",
    layout="wide",
)


st.title("AI 测试用例生成助手")
st.caption(
    "已封装 test-case-xmind skill：提取测试点、人工审核、生成结构化 JSON、检查覆盖率，并导出 XMind / Excel。"
)

work_mode = st.radio(
    "工作模式",
    options=["标准模式（两步：测试点 → 用例）", "简单模式（一步直接出用例）"],
    help="标准模式先由 AI 提取测试点，人工审核通过后再生成用例，质量更可控。",
    horizontal=True,
)
two_step_mode = work_mode.startswith("标准模式")


with st.sidebar:
    st.header("模型配置")

    api_key = st.text_input(
        "API Key",
        value=os.getenv("OPENAI_API_KEY", ""),
        type="password",
        help="运行时临时使用，不会写入文件。",
    )

    base_url = st.text_input(
        "API Base URL",
        value=os.getenv("OPENAI_BASE_URL", ""),
        help="OpenAI 兼容接口地址。使用官方接口时可以留空。",
    )

    model_name = st.text_input(
        "模型名称",
        value=os.getenv("MODEL_NAME", "gpt-4o-mini"),
    )

    json_mode = st.checkbox(
        "启用 JSON mode",
        value=False,
        help="部分模型或公司网关不支持该参数；如果报错，可以关闭。",
    )


col_input, col_sample = st.columns([4, 1])

with col_input:
    st.subheader("需求描述")

with col_sample:
    st.write("")
    if st.button("填入示例需求"):
        st.session_state["requirement"] = SAMPLE_REQUIREMENT
        st.session_state["document_title"] = SAMPLE_TITLE


uploaded_file = st.file_uploader(
    "上传 PRD 文件（Word / PDF / Markdown / 纯文本）",
    type=["docx", "pdf", "md", "markdown", "txt"],
    help="上传后自动提取功能需求章节，过滤背景、修订记录等噪音。",
)

if uploaded_file is not None:
    try:
        with st.spinner("正在解析 PRD 文件..."):
            raw_text = parse_prd(uploaded_file.getvalue(), uploaded_file.name)
            functional_text = extract_functional_sections(raw_text)

        st.session_state["requirement"] = functional_text
        current_title = st.session_state.get("document_title", "")
        if not current_title or current_title == SAMPLE_TITLE:
            st.session_state["document_title"] = uploaded_file.name.rsplit(".", 1)[0]

        st.success(
            f"已解析 {uploaded_file.name}，原文 {len(raw_text)} 字，"
            f"提取功能章节后 {len(functional_text)} 字。"
        )
    except Exception as exc:
        st.error(f"PRD 解析失败：{exc}")


requirement = st.text_area(
    "需求文本",
    value=st.session_state.get("requirement", ""),
    height=280,
    placeholder="请粘贴 PRD、需求说明、接口文档、交互稿说明或功能描述",
    label_visibility="collapsed",
)

document_title = st.text_input(
    "测试用例主题",
    value=st.session_state.get("document_title", SAMPLE_TITLE),
)


if two_step_mode:
    # ========== 标准模式：第一步生成测试点，人工审核，第二步生成用例 ==========
    step1_button = st.button(
        "第一步：生成测试点",
        type="primary",
        use_container_width=True,
    )

    if step1_button:
        if not requirement.strip():
            st.warning("请先输入需求描述。")
            st.stop()

        try:
            with st.spinner("正在分析需求，提取测试点..."):
                points_doc = generate_test_points(
                    requirement=requirement,
                    document_title=document_title.strip() or "AI 测试分析",
                    model_name=model_name,
                    api_key=api_key,
                    base_url=base_url or None,
                    json_mode=json_mode,
                )

                errors = validate_test_points(points_doc)
                if errors:
                    raise ValueError(
                        "模型输出不符合测试点规范：\n- " + "\n- ".join(errors)
                    )

            st.session_state["test_points_doc"] = points_doc
            st.session_state["generation_error"] = None

        except json.JSONDecodeError:
            st.session_state["generation_error"] = (
                "模型输出不是合法 JSON。可以重新生成，或尝试打开 JSON mode。"
            )
        except Exception as exc:
            st.session_state["generation_error"] = f"测试点生成失败：{exc}"

    points_doc = st.session_state.get("test_points_doc")

    if points_doc:
        points_stats = test_points_coverage(points_doc)

        stat_col1, stat_col2, stat_col3, stat_col4 = st.columns(4)
        stat_col1.metric("测试点总数", points_stats["total_points"])
        stat_col2.metric("测试点需求覆盖率", f"{points_stats['coverage_rate']:.0%}")
        stat_col3.metric("未覆盖需求", points_stats["uncovered_requirements"])
        stat_col4.metric("无效引用", len(points_stats["invalid_refs"]))

        prio_col1, prio_col2, prio_col3, prio_col4 = st.columns(4)
        prio_col1.metric("P0 核心安全", points_stats["priority_count"]["P0"])
        prio_col2.metric("P1 主链路", points_stats["priority_count"]["P1"])
        prio_col3.metric("P2 辅助功能", points_stats["priority_count"]["P2"])
        prio_col4.metric("P3 体验边界", points_stats["priority_count"]["P3"])

        st.caption(
            "P0=资金/权限/交易安全　P1=主业务链路　P2=辅助功能　P3=全局体验与边界"
        )

        # 测试点本身不带 type 分类（skill 规范），类型在用例层体现

        if points_stats["uncovered_list"]:
            uncovered_text = "；".join(
                f"{r['id']} {r['text']}" for r in points_stats["uncovered_list"]
            )
            st.error(f"以下需求没有测试点覆盖：{uncovered_text}")

        if points_stats["coverage_gaps"]:
            with st.expander("AI 覆盖差距说明"):
                for gap in points_stats["coverage_gaps"]:
                    st.write(f"- {gap}")

        st.subheader("测试点审核")
        st.caption("勾选要生成用例的测试点。可以编辑文字、删除或手动补充。")

        for idx, point in enumerate(points_doc.get("test_points", [])):
            point_id = point.get("id", f"TP-{idx}")
            row_check, row_edit, row_del = st.columns([8, 1, 1])

            with row_check:
                st.checkbox(
                    f"[{point_id}] "
                    f"[{point.get('priority', '')}] "
                    f"[{point.get('module', '')}] {point.get('description', '')}",
                    key=f"point_check_{point_id}",
                    value=True,
                )

            with row_edit:
                if st.button("✏️", key=f"point_edit_{idx}", help="编辑此测试点"):
                    st.session_state["editing_point_id"] = point_id

            with row_del:
                if st.button("🗑️", key=f"point_del_{idx}", help="删除此测试点"):
                    points_doc["test_points"] = [
                        p for p in points_doc["test_points"]
                        if p.get("id") != point_id
                    ]
                    st.session_state["test_points_doc"] = points_doc
                    st.rerun()

            if st.session_state.get("editing_point_id") == point_id:
                edit_col1, edit_col2, edit_col3 = st.columns([3, 5, 1])
                with edit_col1:
                    new_module = st.text_input(
                        "模块", value=point.get("module", ""), key=f"edit_module_{point_id}",
                    )
                with edit_col2:
                    new_desc = st.text_input(
                        "描述", value=point.get("description", ""), key=f"edit_desc_{point_id}",
                    )
                with edit_col3:
                    if st.button("保存", key=f"edit_save_{point_id}"):
                        for p in points_doc["test_points"]:
                            if p.get("id") == point_id:
                                p["module"] = new_module.strip() or p.get("module")
                                p["description"] = new_desc.strip() or p.get("description")
                        st.session_state["test_points_doc"] = points_doc
                        st.session_state.pop("editing_point_id", None)
                        st.rerun()

        with st.expander("➕ 手动添加测试点"):
            add_col1, add_col2, add_col3, add_col4 = st.columns([2, 5, 1, 1])
            with add_col1:
                new_module = st.text_input("所属模块", key="new_point_module")
            with add_col2:
                new_desc = st.text_input("测试点描述", key="new_point_desc")
            with add_col3:
                new_priority = st.selectbox(
                    "优先级", ["P0", "P1", "P2", "P3"], key="new_point_priority",
                )
            with add_col4:
                if st.button("添加", key="new_point_add_btn", use_container_width=True):
                    if new_desc.strip():
                        # 按所选优先级自动分配下一个连续序号（skill 编号规范）
                        existing = [
                            int(p["id"].split("-")[1])
                            for p in points_doc["test_points"]
                            if str(p.get("id", "")).startswith(f"{new_priority}-")
                            and p["id"].split("-")[1].isdigit()
                        ]
                        next_seq = max(existing, default=0) + 1
                        new_id = f"{new_priority}-{next_seq:03d}"
                        points_doc["test_points"].append({
                            "id": new_id,
                            "requirement_ids": [],
                            "module": new_module.strip() or "手动补充",
                            "description": new_desc.strip(),
                            "priority": new_priority,
                            "expected": "",
                        })
                        st.session_state["test_points_doc"] = points_doc
                        st.rerun()
                    else:
                        st.warning("请填写测试点描述")

        selected_ids = [
            p.get("id") for p in points_doc.get("test_points", [])
            if st.session_state.get(f"point_check_{p.get('id')}", False)
        ]
        selected_points = [
            p for p in points_doc.get("test_points", [])
            if p.get("id") in selected_ids
        ]

        step2_button = st.button(
            f"第二步：基于选中的 {len(selected_points)} 个测试点生成用例",
            type="primary",
            use_container_width=True,
        )

        if step2_button:
            if not selected_points:
                st.warning("请至少勾选一个测试点。")
                st.stop()

            try:
                with st.spinner("正在基于审核通过的测试点生成用例..."):
                    test_case_document = generate_cases_from_points(
                        test_points=selected_points,
                        requirements=points_doc.get("requirements", []),
                        document_title=document_title.strip() or "AI 测试用例",
                        model_name=model_name,
                        api_key=api_key,
                        base_url=base_url or None,
                        json_mode=json_mode,
                    )

                    errors = validate_test_case_document(test_case_document)
                    valid_point_ids = {p.get("id") for p in selected_points}
                    matrix_errors = validate_cases_matrix(
                        test_case_document, valid_point_ids=valid_point_ids
                    )
                    all_errors = errors + matrix_errors
                    if all_errors:
                        raise ValueError(
                            "模型输出不符合用例矩阵规范：\n- "
                            + "\n- ".join(all_errors)
                        )

                    output_dir = Path(__file__).resolve().parent / "output"
                    output_dir.mkdir(exist_ok=True)
                    (output_dir / "cases.json").write_text(
                        json.dumps(test_case_document, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )

                    coverage = coverage_report(test_case_document)
                    coverage["requirement_table"].to_csv(
                        output_dir / "coverage.csv",
                        index=False,
                        encoding="utf-8-sig",
                    )

                st.session_state["test_case_document"] = test_case_document
                st.session_state["generation_error"] = None

            except json.JSONDecodeError:
                st.session_state["test_case_document"] = None
                st.session_state["generation_error"] = (
                    "模型输出不是合法 JSON。可以重新生成，或尝试打开 JSON mode。"
                )
            except Exception as exc:
                st.session_state["test_case_document"] = None
                st.session_state["generation_error"] = f"用例生成失败：{exc}"

else:
    # ========== 简单模式：一步直接生成用例 ==========
    generate_button = st.button(
        "生成测试用例",
        type="primary",
        use_container_width=True,
    )

    if generate_button:
        if not requirement.strip():
            st.warning("请先输入需求描述。")
            st.stop()

        try:
            with st.spinner("正在生成并校验测试用例..."):
                test_case_document = generate_test_cases(
                    requirement=requirement,
                    document_title=document_title.strip() or "AI 测试用例",
                    model_name=model_name,
                    api_key=api_key,
                    base_url=base_url or None,
                    json_mode=json_mode,
                )

                validation_errors = validate_test_case_document(test_case_document)

                if validation_errors:
                    raise ValueError(
                        "模型输出不符合 test-case-xmind 规范：\n- "
                        + "\n- ".join(validation_errors)
                    )

                output_dir = Path(__file__).resolve().parent / "output"
                output_dir.mkdir(exist_ok=True)
                (output_dir / "cases.json").write_text(
                    json.dumps(test_case_document, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

                coverage = coverage_report(test_case_document)
                coverage["requirement_table"].to_csv(
                    output_dir / "coverage.csv",
                    index=False,
                    encoding="utf-8-sig",
                )

            st.session_state["test_case_document"] = test_case_document
            st.session_state["generation_error"] = None

        except json.JSONDecodeError:
            st.session_state["test_case_document"] = None
            st.session_state["generation_error"] = (
                "模型输出不是合法 JSON。可以重新生成，或尝试打开 JSON mode。"
            )

        except Exception as exc:
            st.session_state["test_case_document"] = None
            st.session_state["generation_error"] = f"生成失败：{exc}"


if st.session_state.get("generation_error"):
    st.error(st.session_state["generation_error"])


test_case_document = st.session_state.get("test_case_document")

if test_case_document:
    summary = count_test_case_document(test_case_document)
    coverage = coverage_report(test_case_document)

    st.subheader("生成结果")

    coverage_col1, coverage_col2, coverage_col3, coverage_col4 = st.columns(4)
    coverage_col1.metric("需求覆盖率", f"{coverage['coverage_rate']:.0%}")
    coverage_col2.metric("已覆盖需求", coverage["covered_requirements"])
    coverage_col3.metric("未覆盖需求", coverage["uncovered_requirements"])
    coverage_col4.metric("无效引用", coverage["invalid_reference_count"])

    count_col1, count_col2, count_col3, count_col4 = st.columns(4)
    count_col1.metric("模块", summary["modules"])
    count_col2.metric("用例", summary["cases"])
    count_col3.metric("步骤", summary["steps"])
    count_col4.metric("重复标题", coverage["duplicate_title_count"])

    if coverage["uncovered_requirements"]:
        requirement_table = coverage["requirement_table"]
        uncovered_rows = requirement_table[requirement_table["状态"] == "未覆盖"]
        uncovered_text = "；".join(
            f"{row['需求ID']} {row['需求描述']}"
            for _, row in uncovered_rows.iterrows()
        )
        st.error(f"存在未覆盖需求：{uncovered_text}")

    if coverage["missing_reference_cases"]:
        st.warning(
            "以下用例没有关联需求项：" + "；".join(coverage["missing_reference_cases"])
        )

    if coverage["invalid_reference_count"]:
        st.warning("存在无效需求引用。")
        st.dataframe(
            coverage["invalid_reference_table"],
            use_container_width=True,
            hide_index=True,
        )

    quality_col1, quality_col2, quality_col3 = st.columns(3)
    quality_col1.metric("正向场景用例", coverage["positive_count"])
    quality_col2.metric("反向场景用例", coverage["negative_count"])
    quality_col3.metric("边界场景用例", coverage["boundary_count"])

    st.subheader("需求覆盖明细")
    st.dataframe(
        coverage["requirement_table"],
        use_container_width=True,
        hide_index=True,
    )

    st.dataframe(
        cases_to_dataframe(test_case_document),
        use_container_width=True,
        hide_index=True,
    )

    export_col1, export_col2, export_col3 = st.columns(3)

    with export_col1:
        st.download_button(
            label="导出 XMind（默认）",
            data=to_xmind_bytes(test_case_document),
            file_name="test-cases.xmind",
            mime="application/x-xmind",
            use_container_width=True,
        )

    with export_col2:
        st.download_button(
            label="导出 Excel",
            data=to_excel_bytes(test_case_document),
            file_name="test-cases.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    with export_col3:
        st.download_button(
            label="导出覆盖明细",
            data=to_coverage_csv_bytes(test_case_document),
            file_name="coverage.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with st.expander("查看用例详情"):
        for module in test_case_document.get("modules", []):
            st.markdown(f"## {module.get('name', '未命名模块')}")

            for case_index, case in enumerate(module.get("cases", []), start=1):
                st.markdown(f"### {case_index}. {case.get('title', '未命名用例')}")
                st.write(f"**关联需求：** {'、'.join(case.get('requirement_ids', []))}")
                st.write(
                    f"**关联测试点：** {'、'.join(case.get('test_point_ids', []))}　"
                    f"**优先级：** {case.get('priority', '')}　"
                    f"**类型：** {case.get('type', '')}　"
                    f"**角色/状态：** {case.get('role_state', '')}"
                )
                st.write(f"**前置条件：** {case.get('precondition', '')}")
                st.write("**步骤与预期：**")

                for step_index, step in enumerate(case.get("steps", []), start=1):
                    st.markdown(f"**步骤 {step_index}：** {step.get('action', '')}")
                    st.markdown(f"**预期结果：** {step.get('expected', '')}")

                st.divider()

    with st.expander("查看结构化 cases.json"):
        st.json(test_case_document)
