#!/bin/bash
# 双击这个文件即可启动「小小词典」
cd "$(dirname "$0")" || exit 1

PLIST="$HOME/Library/LaunchAgents/local.kiddict.server.plist"

# 装了「点收藏夹自动启动」之后，端口由系统（launchd）托管。
# 这时不能再自己 bind 端口，直接打开网址 —— 打开的动作本身就会唤醒服务。
if [ -f "$PLIST" ]; then
  PORT=$(/usr/libexec/PlistBuddy -c "Print :Sockets:Listeners:SockServiceName" "$PLIST" 2>/dev/null || echo 8765)
  echo "打开 http://127.0.0.1:$PORT/ （服务由系统按需启动，不用手动开）"
  open "http://127.0.0.1:$PORT/"
  exit 0
fi

exec ./run.sh "$@"