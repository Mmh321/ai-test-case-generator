#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "首次运行：创建虚拟环境..."
  python3 -m venv .venv
fi

source ".venv/bin/activate"

# 加载本地私密配置，不要提交 .env 到 Git。
if [ -f ".env" ]; then
  set -a
  source ".env"
  set +a
fi

# 写入空邮箱凭据，跳过 Streamlit 首次启动的 Email 提示。
export STREAMLIT_CONFIG_DIR="$PWD/.streamlit"
mkdir -p "$STREAMLIT_CONFIG_DIR"
if [ ! -f "$STREAMLIT_CONFIG_DIR/credentials.toml" ]; then
  printf '[general]\nemail = ""\n' > "$STREAMLIT_CONFIG_DIR/credentials.toml"
fi

if [ ! -f ".venv/.deps_installed" ]; then
  echo "首次运行：安装依赖..."
  pip install -r requirements.txt
  touch ".venv/.deps_installed"
fi

echo "启动 AI 测试用例生成助手..."
echo "页面地址：http://localhost:8501"
exec streamlit run app.py --server.address 127.0.0.1 --server.port 8501
