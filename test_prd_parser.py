"""PRD 解析器自测脚本：验证章节识别和噪音过滤。"""

from prd_parser import extract_functional_sections


SAMPLE = """# 项目背景
本项目为了提升用户体验，重构登录模块。

# 修订记录
2025-01-01 初稿
2025-01-10 增加验证码

# 功能需求
## 用户登录
支持账号密码登录，密码错误5次锁定账号10分钟。

## 验证码登录
手机号获取验证码，60秒有效期，输错3次失效。

## 记住密码
勾选后7天内免登录，清除缓存后失效。

# 术语表
PRD: 产品需求文档
"""


def main() -> None:
    result = extract_functional_sections(SAMPLE.strip())
    print("--- 提取结果 ---")
    print(result)
    print(f"--- 字数：{len(result)} ---")

    assert "项目背景" not in result, "背景没被过滤"
    assert "修订记录" not in result, "修订记录没被过滤"
    assert "术语表" not in result, "术语表没被过滤"
    assert "用户登录" in result, "功能章节被误删"
    assert "验证码" in result, "功能章节被误删"
    assert "记住密码" in result, "功能章节被误删"
    print("自测通过")


if __name__ == "__main__":
    main()

