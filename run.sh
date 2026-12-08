#!/bin/bash
# 命令行启动：./run.sh            → 打开 http://127.0.0.1:8765/
#              ./run.sh --port 9000
set -uo pipefail
cd "$(dirname "$0")" || exit 1
APP_DIR="$(pwd)"

PLIST="$HOME/Library/LaunchAgents/local.kiddict.server.plist"

# 装了「点收藏夹自动启动」之后，端口交给系统托管，自己再 bind 会失败。
# 不带参数时就别硬起了，直接打开网址（这个动作会唤醒服务）。
if [ -f "$PLIST" ] && [ "$#" -eq 0 ]; then
  PORT=$(/usr/libexec/PlistBuddy -c "Print :Sockets:Listeners:SockServiceName" "$PLIST" 2>/dev/null || echo 8765)
  echo "「按需启动」已安装：打开 http://127.0.0.1:$PORT/ 就会自动拉起，不需要手动运行。"
  echo "（想自己手动跑一份：./run.sh --port 9000；想取消托管：双击「卸载自动启动.command」）"
  open "http://127.0.0.1:$PORT/"
  exit 0
fi

# 装了「发音包」就用里面的 python（Kokoro 的依赖装在那个 venv 里）
PY="python3"
[ -x ".venv/bin/python" ] && PY=".venv/bin/python"

if [ ! -f "data/ecdict.db" ]; then
  echo "第一次运行，正在把 ECDICT 的 CSV 转成数据库（几秒钟）……"
  "$PY" build_db.py || { echo "构建失败，请确认 data/ecdict.csv 存在"; exit 1; }
fi

# 用绝对路径启动：这样 ps / pgrep 里能看到完整路径，排错方便
exec "$PY" "$APP_DIR/app.py" "$@"