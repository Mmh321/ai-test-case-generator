#!/usr/bin/env python3
"""校验测试点输出的基础结构、优先级分组和禁用内容。"""

from __future__ import annotations

import re
import sys
from pathlib import Path


REQUIRED_HEADINGS = ("P0", "P1", "P2", "P3")
ID_PATTERN = re.compile(r"^P[0-3]-\d{3}$")

FORBIDDEN_PATTERNS = (
    ("网页地址", re.compile(r"https?://\S+")),
    ("路由片段", re.compile(r"#/[A-Za-z0-9_\-/?=&]+")),
    ("接口路径", re.compile(r"/api/", re.IGNORECASE)),
    ("内部错误码", re.compile(r"\b[A-Z]{3,}_[A-Z0-9_]{2,}\b")),
)


def validate(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    for heading in REQUIRED_HEADINGS:
        if not re.search(rf"(?m)^##\s+{heading}(?::|（|：|\s|$)", text):
            errors.append(f"缺少优先级分组：{heading}")

    priority_rows: dict[str, list[list[str]]] = {heading: [] for heading in REQUIRED_HEADINGS}
    current_priority = ""
    for line in text.splitlines():
        stripped = line.strip()
        heading_match = re.match(r"^##\s+(P[0-3])(?::|（|：|\s|$)", stripped)
        if heading_match:
            current_priority = heading_match.group(1)
            continue
        if stripped.startswith("#"):
            current_priority = ""
            continue
        if stripped.startswith("|") and not stripped.startswith("|---"):
            columns = [cell.strip() for cell in stripped.strip("|").split("|")]
            if current_priority and columns and columns[0] != "编号":
                priority_rows[current_priority].append(columns)

    for heading, rows in priority_rows.items():
        if not rows:
            errors.append(f"{heading} 分组没有测试点数据行")
            continue
        for row in rows:
            columns = row
            if len(columns) < 4:
                errors.append(f"表格列数不足：{row}")
                continue
            if not ID_PATTERN.fullmatch(columns[0]):
                errors.append(f"编号格式异常：{columns[0]}")
            if not columns[1] or not columns[2] or not columns[3]:
                errors.append(f"模块、测试点或预期结果为空：{columns[0]}")

    for label, pattern in FORBIDDEN_PATTERNS:
        matches = pattern.findall(text)
        if matches:
            errors.append(f"发现疑似{label}，共 {len(matches)} 处")

    if "需要确认" not in text and "待确认" not in text:
        errors.append('缺少待确认说明；若需求完全清晰，请在覆盖总览中写"无待确认项"')

    return errors


def main() -> int:
    if len(sys.argv) != 2:
        print("用法：python3 validate_output.py <测试点输出.md>")
        return 2

    path = Path(sys.argv[1]).expanduser()
    if not path.is_file():
        print(f"文件不存在：{path}")
        return 2

    errors = validate(path)
    if errors:
        print("校验未通过：")
        for error in errors:
            print(f"- {error}")
        return 1

    print("校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
