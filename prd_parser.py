"""
PRD 文件解析模块

支持上传 Word / PDF / Markdown / 纯文本格式的 PRD，自动提取功能需求相关章节，
过滤掉背景、修订记录、术语表等非功能性噪音，只把干净的功能描述喂给大模型。
"""

from __future__ import annotations

import io
import re


# 保留章节：标题里出现这些词就认为是功能需求相关内容
KEEP_KEYWORDS = (
    "功能", "需求", "角色", "权限", "流程", "交互", "接口",
    "数据", "规则", "场景", "页面", "字段", "业务", "用例",
    "登录", "注册", "管理", "列表", "详情", "新增", "编辑",
    "删除", "查询", "搜索", "导入", "导出", "审核", "通知",
    "消息", "报表", "统计", "配置", "设置", "上传", "下载",
    "订单", "支付", "用户", "商品", "内容", "评论", "收藏",
)

# 过滤章节：标题里出现这些词就认为是不需要生成用例的噪音
DROP_KEYWORDS = (
    "修订", "背景", "术语", "目录", "致谢", "版权",
    "版本历史", "变更记录", "参考资料", "附录", "参考文献",
    "名词解释", "缩写", "版权声明", "审批", "签名",
)

# 常见标题格式：Markdown #、数字编号、中文序号、括号序号
HEADING_PATTERN = re.compile(
    r"^\s*("
    r"#+\s*.+"                                   # Markdown 标题
    r"|[一二三四五六七八九十]+\s*[、.．]\s*\S+"    # 一、概述
    r"|\d+\s*[、.．]\s*\S+"                       # 1. 或 1、
    r"|\d+\.\d+(\.\d+)*\s+\S+"                   # 1.1 或 1.1.1
    r"|\d+\s+\S+"                                # 1 项目背景（数字+空格+内容）
    r"|[（(][一二三四五六七八九十\d]+[)）]\s*\S+"   # （一） 或 (1)
    r")\s*$"
)

def parse_prd(file_bytes: bytes, file_name: str) -> str:
    """
    根据 file_name 后缀选择解析器，返回原始文本。
    支持：.docx / .pdf / .md / .markdown / .txt
    """
    suffix = file_name.lower().rsplit(".", 1)[-1]

    if suffix == "docx":
        return _parse_docx(file_bytes)
    if suffix == "pdf":
        return _parse_pdf(file_bytes)
    if suffix in ("md", "markdown", "txt"):
        return file_bytes.decode("utf-8", errors="replace")

    raise ValueError(
        f"暂不支持 .{suffix} 格式。请上传 Word(.docx)、PDF、Markdown 或纯文本文件。"
    )


def _parse_docx(file_bytes: bytes) -> str:
    """解析 Word 文档，按段落拼接纯文本。"""
    from docx import Document

    document = Document(io.BytesIO(file_bytes))
    lines = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        # Word 的标题样式前面加 #，方便后续按标题切分
        style_name = (paragraph.style.name or "").lower()
        if "heading" in style_name or "标题" in (paragraph.style.name or ""):
            lines.append(f"# {text}")
        else:
            lines.append(text)

    # 表格里的内容也读出来，很多 PRD 的字段定义在表格里
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            line = " | ".join(cell for cell in cells if cell)
            if line:
                lines.append(line)

    return "\n".join(lines)


def _parse_pdf(file_bytes: bytes) -> str:
    """解析 PDF，按页拼接纯文本。"""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(file_bytes))
    lines = []
    for page in reader.pages:
        text = page.extract_text() or ""
        lines.extend(line.strip() for line in text.splitlines() if line.strip())

    return "\n".join(lines)


def extract_functional_sections(raw_text: str) -> str:
    """
    从 PRD 原文中提取功能需求相关章节。

    策略：
    1. 按「标题行」把全文切成多个章节块
    2. 依据标题关键词判断该块是保留还是丢弃
    3. 没有标题识别结果、或保留内容太短时，退回全文
    """
    lines = raw_text.splitlines()

    # 按「当前标题」分组正文
    sections: list[dict] = []
    current_title = "前言"
    current_body: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped and HEADING_PATTERN.match(stripped):
            # 遇到新标题：先把上一段收尾
            if current_body:
                sections.append({
                    "title": current_title,
                    "body": "\n".join(current_body).strip(),
                })
                current_body = []
            current_title = stripped.lstrip("#").strip()
        else:
            if stripped:
                current_body.append(stripped)

    if current_body:
        sections.append({
            "title": current_title,
            "body": "\n".join(current_body).strip(),
        })

    # 没有识别到任何标题，说明这份 PRD 没有明显章节结构，返回全文
    if not sections:
        return raw_text.strip()

    kept_blocks: list[str] = []
    for section in sections:
        title = section["title"]
        if _should_keep(title):
            kept_blocks.append(f"【{title}】\n{section['body']}")

    extracted = "\n\n".join(kept_blocks)

    # 完全没保留任何章节，说明关键词全被过滤，退回全文避免漏信息
    if not kept_blocks:
        return raw_text.strip()

    return extracted


def _should_keep(title: str) -> bool:
    """标题里命中过滤词直接丢弃；否则命中保留词就保留；都没命中保守保留。"""
    for word in DROP_KEYWORDS:
        if word in title:
            return False
    for word in KEEP_KEYWORDS:
        if word in title:
            return True
    # 没命中任何关键词的章节保守保留，避免漏掉「3.2 注册页说明」这种具体小节
    return True

