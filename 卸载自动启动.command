#!/bin/bash
# 双击这个文件 → 取消「点收藏夹自动启动」，恢复成以前手动启动的样子
set -uo pipefail

LABEL="local.kiddict.server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

say() { printf '%s\n' "$*"; }

trap 'rc=$?; if [ "$rc" -ne 0 ]; then say ""; say "卸载没有完成（退出码 $rc）"; if [ -t 0 ]; then read -r -p "按回车键关闭…" _ || true; fi; fi' EXIT

say "小小词典 · 卸载「点收藏夹自动启动」"
say "----------------------------------------"

# 先记下端口（配置删掉之后就查不到了）
PORT="8765"
if [ -f "$PLIST" ]; then
  PORT=$(/usr/libexec/PlistBuddy -c "Print :Sockets:Listeners:SockServiceName" "$PLIST" 2>/dev/null || echo 8765)
fi

if ! launchctl print "gui/$UID/$LABEL" >/dev/null 2>&1; then
  say "· 服务当前没有加载"
else
  launchctl bootout "gui/$UID/$LABEL" 2>&1 | grep -v '^$'
  say "· 已停止并移除服务（正在运行的词典进程也会被关掉）"
fi

if [ -f "$PLIST" ]; then
  rm -f "$PLIST" && say "· 已删除 $PLIST"
else
  say "· 配置文件本来就不存在"
fi

# 保险起见，清掉可能残留的监听进程（只认本目录的 app.py）
for pid in $(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null); do
  cmd=$(ps -o command= -p "$pid" 2>/dev/null)
  case "$cmd" in
    *app.py*) kill "$pid" 2>/dev/null && say "· 关掉了残留进程 pid=$pid" ;;
  esac
done

say ""
say "----------------------------------------"
say "  已恢复原样。现在只能手动启动："
say "  双击「启动小小词典.command」，或 ./run.sh"
say "----------------------------------------"
if [ -t 0 ]; then read -r -p "按回车键关闭…" _ || true; fi
exit 0