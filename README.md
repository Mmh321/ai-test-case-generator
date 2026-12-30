# AI 测试用例生成助手

这是一个面向测试岗位的 AI 工具。

它已封装两个 skill：`test-case-xmind`（用例格式规范）和 `测试点`（测试分析规范）。

工作流分两步：

1. **第一步（AI 测试性分析）**：按「测试点」skill 从 PRD 提取测试点。每条测试点带模块、描述、预期结果、六类分类（正向/反向/边界/异常/状态/权限）和 P0-P3 优先级分级。人工在页面上审核：勾选、编辑、删除、手动补充。
2. **第二步（结构化用例生成）**：基于审核通过的测试点，按 `test-case-xmind` skill 生成结构化 JSON 用例。程序自动校验格式、计算需求覆盖率，导出 `.xmind`、`.xlsx` 和覆盖明细。

## 功能

- 上传 PRD 文件（Word / PDF / Markdown / 纯文本），自动提取功能需求章节。
- 过滤背景、修订记录、术语表等非功能性噪音，只把功能描述喂给大模型。
- 粘贴 PRD、需求说明、接口说明、交互稿描述或功能描述。
- 提取原子化需求项，生成 `REQ-001` 这类需求 ID。
- 调用 OpenAI 兼容大模型接口。
- 按 `test-case-xmind` skill 输出结构化 JSON。
- 每条用例标注 `requirement_ids`。
- 自动执行 skill 的 `validate_cases.py` 校验。
- 校验需求 ID、重复需求 ID、无效需求引用和缺失关联。
- 统计需求覆盖率、正向用例、反向用例、边界用例和重复标题。
- 页面标红未覆盖需求项。
- 一键导出 XMind。
- 一键导出标准 Excel 模板。
- 一键导出需求覆盖明细 CSV。

## 项目结构

```text
ai-test-case-generator/
├── app.py             # Streamlit 页面和主流程
├── llm.py             # 模型调用和 JSON 提取
├── prd_parser.py      # PRD 文件解析和功能章节提取
├── prompt.py          # 封装 skill 规则后的提示词
├── skill_bridge.py    # skill 校验、覆盖率统计和格式导出
├── exporter.py        # skill_bridge 的兼容入口
├── sample_data.py     # 演示用示例需求
├── skill/             # 内置的 test-case-xmind skill
│   ├── SKILL.md
│   ├── references/
│   │   ├── case_schema.md
│   │   └── coverage_rules.md
│   └── scripts/
│       ├── validate_cases.py
│       ├── export_xmind.py
│       └── export_excel.py
├── skill_test_points/ # 内置的测试点 skill（P0-P3 分级、提取地图、检查表）
│   ├── SKILL.md
│   ├── references/    # 需求识别、维度提取地图
│   ├── templates/     # 测试点输出模板、用例矩阵模板
│   ├── checklists/    # 覆盖自查检查表
│   └── scripts/       # 输出结构校验脚本
├── requirements.txt
└── README.md
```

## 安装和运行

```bash
cd ai-test-case-generator
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

运行后浏览器通常会自动打开：

```text
http://localhost:8501
```

## 模型配置

在页面左侧填写：

1. API Key。
2. API Base URL。
3. 模型名称。

如果使用公司内部模型网关，Base URL 必须兼容 OpenAI Chat Completions 接口。

也可以复制 `.env.example` 为 `.env` 后配置：

```bash
cp .env.example .env
```

```text
OPENAI_API_KEY=你的key
OPENAI_BASE_URL=你的模型接口地址
MODEL_NAME=你的模型名称
```

注意：当前版本没有自动加载 `.env`。启动前可以手动导出环境变量，或后续增加 `python-dotenv`。

## 使用步骤

1. 打开页面。
2. 在左侧填写模型配置。
3. 点击「填入示例需求」，或粘贴自己的需求。
4. 点击「生成测试用例」。
5. 检查需求覆盖率、未覆盖需求和用例表格。
6. 检查并修正明显错误的用例草稿。
7. 点击「导出 XMind」。
8. 按需导出 Excel 或覆盖明细 CSV。

每次成功生成后，程序会保存：

```text
output/cases.json
output/coverage.csv
```

## JSON 结构

```json
{
  "title": "登录功能测试用例",
  "requirements": [
    {
      "id": "REQ-002",
      "text": "密码长度为 8 到 20 位。"
    }
  ],
  "modules": [
    {
      "name": "登录",
      "cases": [
        {
          "requirement_ids": ["REQ-002"],
          "title": "密码长度低于 8 位时登录失败",
          "precondition": "用户已打开登录页面。",
          "steps": [
            {
              "action": "输入合法邮箱和 7 位密码，并提交登录表单。",
              "expected": "系统提示账号或密码错误，页面停留在登录页。"
            }
          ]
        }
      ]
    }
  ]
}
```

`export_excel.py` 导出时会自动生成 `TC-001` 这类用例编号。  
`requirement_ids` 只用于需求追溯，不改变 XMind 的标准脑图模板。

## 覆盖指标

| 指标 | 含义 |
|---|---|
| 需求覆盖率 | 已被用例引用的需求项 / 需求项总数 |
| 未覆盖需求 | 没有任何用例关联的需求项 |
| 无效引用 | 用例引用了不存在的需求 ID |
| 正向场景用例 | 包含成功、通过、正常、有效等描述的用例 |
| 反向场景用例 | 包含失败、错误、无效、锁定、拒绝等描述的用例 |
| 边界场景用例 | 包含边界、最大、最小、长度、临界等描述的用例 |
| 重复标题 | 相同标题的重复数量 |

注意：正向、反向和边界统计是关键词辅助判断，最终覆盖判断仍应由测试人员确认。

## 当前边界

当前版本是演示版，不包含：

- Word、PDF、Markdown 文件上传。
- 图片和截图识别。
- 用例人工编辑。
- 公司测试平台同步。
- 历史 Bug 数据分析。
- 用户登录和多人协作。

这些功能可以作为二期扩展。

## 演示建议

演示时使用内置登录需求即可。

展示流程：

1. 说明测试用例编写耗时。
2. 展示工具页面。
3. 点击「填入示例需求」。
4. 点击「生成测试用例」。
5. 展示需求覆盖率、未覆盖需求、无效引用和需求覆盖明细。
6. 展示正常场景、边界场景、异常场景和兼容性场景。
7. 导出 XMind。
8. 导出 Excel 和覆盖明细 CSV。
9. 总结：AI 生成草稿，skill 保证结构，需求追溯保证覆盖可检查，测试人员负责最终判断。
