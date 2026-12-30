import json
import os
import re

from openai import OpenAI

from prompt import (
    CASES_FROM_POINTS_SYSTEM_PROMPT,
    CASES_FROM_POINTS_USER_PROMPT_TEMPLATE,
    SYSTEM_PROMPT,
    TEST_POINTS_SYSTEM_PROMPT,
    TEST_POINTS_USER_PROMPT_TEMPLATE,
    USER_PROMPT_TEMPLATE,
)


def _get_config(name: str) -> str | None:
    """读取配置：优先 Streamlit 云端 secrets，其次本地环境变量/.env。"""
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        # 本地直接运行时没有 secrets，走环境变量即可。
        pass
    return os.getenv(name)


def build_messages(requirement: str, document_title: str) -> list[dict]:
    """构造发送给大模型的消息。"""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": USER_PROMPT_TEMPLATE.format(
                document_title=document_title,
                requirement=requirement,
            ),
        },
    ]


def extract_json(content: str) -> dict:
    """从模型返回内容中提取 JSON，兼容少量 Markdown 代码块。"""
    text = content.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or start >= end:
        raise ValueError("模型输出中没有找到 JSON")

    return json.loads(text[start : end + 1])


def generate_test_cases(
    requirement: str,
    document_title: str = "AI 测试用例",
    model_name: str = "gpt-4o-mini",
    api_key: str | None = None,
    base_url: str | None = None,
    json_mode: bool = False,
) -> dict:
    """调用 OpenAI 兼容接口，生成 test-case-xmind 结构的测试用例文档。"""
    if not requirement.strip():
        raise ValueError("需求描述不能为空")

    api_key = api_key or _get_config("OPENAI_API_KEY")
    base_url = base_url or _get_config("OPENAI_BASE_URL") or None
    model_name = model_name or _get_config("MODEL_NAME") or "gpt-4o-mini"

    if not api_key:
        raise RuntimeError("缺少 API Key，请在左侧填写 OPENAI_API_KEY")

    client = OpenAI(api_key=api_key, base_url=base_url)

    request_params = {
        "model": model_name,
        "temperature": 0.2,
        "messages": build_messages(requirement, document_title),
    }

    # 不是所有内部网关都支持 JSON mode，所以做成可选项。
    if json_mode:
        request_params["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**request_params)
    content = response.choices[0].message.content or ""
    data = extract_json(content)

    if not isinstance(data.get("modules"), list) or not data.get("modules"):
        raise ValueError("模型输出缺少非空的 modules 数组")

    return data


def _build_client(
    api_key: str | None,
    base_url: str | None,
    model_name: str | None,
) -> tuple[OpenAI, str]:
    """构造 OpenAI 客户端并解析模型名，供多个生成函数复用。"""
    api_key = api_key or _get_config("OPENAI_API_KEY")
    base_url = base_url or _get_config("OPENAI_BASE_URL") or None
    model_name = model_name or _get_config("MODEL_NAME") or "gpt-4o-mini"

    if not api_key:
        raise RuntimeError("缺少 API Key，请在左侧填写 OPENAI_API_KEY")

    return OpenAI(api_key=api_key, base_url=base_url), model_name


def generate_test_points(
    requirement: str,
    document_title: str = "AI 测试分析",
    model_name: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    json_mode: bool = False,
) -> dict:
    """调用 OpenAI 兼容接口，第一步：从需求材料中提取测试点。"""
    if not requirement.strip():
        raise ValueError("需求描述不能为空")

    client, resolved_model = _build_client(api_key, base_url, model_name)

    request_params = {
        "model": resolved_model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": TEST_POINTS_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": TEST_POINTS_USER_PROMPT_TEMPLATE.format(
                    document_title=document_title,
                    requirement=requirement,
                ),
            },
        ],
    }

    if json_mode:
        request_params["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**request_params)
    content = response.choices[0].message.content or ""
    data = extract_json(content)

    if not isinstance(data.get("test_points"), list) or not data.get("test_points"):
        raise ValueError("模型输出缺少非空的 test_points 数组")

    return data


def generate_cases_from_points(
    test_points: list[dict],
    requirements: list[dict],
    document_title: str = "AI 测试用例",
    model_name: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
    json_mode: bool = False,
) -> dict:
    """调用 OpenAI 兼容接口，第二步：基于审核通过的测试点生成用例。"""
    if not test_points:
        raise ValueError("测试点列表不能为空")

    # 把测试点和需求项格式化成易读文本，方便模型理解
    requirements_text = "\n".join(
        f"{req.get('id', '')}: {req.get('text', '')}" for req in requirements
    )
    test_points_text = "\n".join(
        f"[{p.get('id', '')}] [{p.get('module', '')}] "
        f"关联需求:{','.join(p.get('requirement_ids', []))} "
        f"[{p.get('priority', '')}] "
        f"描述:{p.get('description', '')} "
        f"预期:{p.get('expected', '')}"
        for p in test_points
    )

    client, resolved_model = _build_client(api_key, base_url, model_name)

    request_params = {
        "model": resolved_model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": CASES_FROM_POINTS_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": CASES_FROM_POINTS_USER_PROMPT_TEMPLATE.format(
                    document_title=document_title,
                    requirements_text=requirements_text,
                    test_points_text=test_points_text,
                ),
            },
        ],
    }

    if json_mode:
        request_params["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**request_params)
    content = response.choices[0].message.content or ""
    data = extract_json(content)

    if not isinstance(data.get("modules"), list) or not data.get("modules"):
        raise ValueError("模型输出缺少非空的 modules 数组")

    return data
