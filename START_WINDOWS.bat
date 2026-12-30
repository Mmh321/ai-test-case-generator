@echo off
cd /d "%~dp0"

if not exist ".venv" (
  echo 首次运行：创建虚拟环境...
  python -m venv .venv
)

call ".venv\Scripts\activate.bat"

if not exist ".venv\.deps_installed" (
  echo 首次运行：安装依赖...
  pip install -r requirements.txt
  type nul > ".venv\.deps_installed"
)

echo 启动 AI 测试用例生成助手...
echo 页面地址：http://localhost:8501
streamlit run app.py --server.address 127.0.0.1 --server.port 8501
pause
