#!/usr/bin/env bash
cd "$(dirname "$0")"
./start.sh
status=$?
if [ "$status" -ne 0 ]; then
  echo ""
  echo "启动失败，退出码：$status"
  echo "请截图或复制这个窗口里的完整错误内容。"
  read -n 1 -s -r -p "按任意键关闭窗口..."
fi
exit "$status"
