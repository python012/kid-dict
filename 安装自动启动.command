#!/bin/bash
# ---------------------------------------------------------------
#  双击这个文件 → 安装「点收藏夹就自动启动」的按需服务
#
#  做的事：往 ~/Library/LaunchAgents 里放一个 launchd 配置，让系统
#  常驻监听 http://127.0.0.1:8765/ 这个端口。没人访问时 python 不运行；
#  浏览器一连上来，系统才把 python 拉起来服务；空闲一段时间后它自己退出。
#
#  想恢复原样：双击「卸载自动启动.command」。
# ---------------------------------------------------------------
set -uo pipefail

cd "$(dirname "$0")" || exit 1
APP_DIR="$(pwd)"

LABEL="local.kiddict.server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
PORT="${KIDDICT_PORT:-8765}"
HOST="${KIDDICT_HOST:-127.0.0.1}"
IDLE="${KIDDICT_IDLE_EXIT:-600}"          # 空闲 10 分钟自动退出，0 = 一直开着
LOG_DIR="$APP_DIR/data/logs"
LOG_FILE="$LOG_DIR/server.log"

# KIDDICT_DRY_RUN=1 ./安装自动启动.command → 只生成配置并打印，不装进系统
DRY="${KIDDICT_DRY_RUN:-0}"
if [ "$DRY" = "1" ]; then
  PLIST="$APP_DIR/data/logs/preview.plist"
fi

say()  { printf '%s\n' "$*"; }
fail() { say ""; say "✗ $*"; say ""; if [ -t 0 ]; then read -r -p "按回车键关闭…" _ || true; fi; exit 1; }

# 出错时别让窗口一闪而过
trap 'rc=$?; if [ "$rc" -ne 0 ]; then say ""; say "安装没有完成（退出码 $rc）"; if [ -t 0 ]; then read -r -p "按回车键关闭…" _ || true; fi; fi' EXIT

say "小小词典 · 安装「点收藏夹自动启动」"
say "----------------------------------------"

# ---------- 1. 找一个能用的 python3 ----------
PY=""
for cand in "$APP_DIR/.venv/bin/python" "$(command -v python3 2>/dev/null)" /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  [ -n "$cand" ] && [ -x "$cand" ] || continue
  if "$cand" -c 'from http.server import ThreadingHTTPServer' 2>/dev/null; then
    PY="$cand"; break
  fi
done
[ -n "$PY" ] || fail "找不到可用的 python3（需要 3.7 以上）"
RUNPY="$PY"
[ -x "$APP_DIR/.venv/bin/python" ] && RUNPY="$APP_DIR/.venv/bin/python"
say "· 解释器: $RUNPY  ($("$RUNPY" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])'))"
[ -x "$APP_DIR/.venv/bin/python" ] || say "  （没装发音包，用系统 python；想要更好的发音见 README）"

# ---------- 2. 数据库 ----------
if [ ! -f "data/ecdict.db" ]; then
  say "· 第一次运行，正在建数据库……"
  "$PY" build_db.py || fail "建库失败，请确认 data/ecdict.csv 存在"
fi

# ---------- 3. 把手动开着的实例关掉，免得抢端口 ----------
free_port() {
  local pids
  pids=$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | tr '\n' ' ')
  [ -z "${pids// }" ] && return 0
  local ours="" other=""
  for pid in $pids; do
    local cmd
    cmd=$(ps -o command= -p "$pid" 2>/dev/null)
    if printf '%s' "$cmd" | grep -q "app.py"; then ours="$ours $pid"; else other="$other $pid"; fi
  done
  if [ -n "${other// }" ]; then
    say "✗ 端口 $PORT 被别的程序占用了："
    for pid in $other; do say "    $(ps -o command= -p "$pid" 2>/dev/null)"; done
    fail "请先关掉它，或用 KIDDICT_PORT=其它端口 重装"
  fi
  if [ -n "${ours// }" ]; then
    say "· 关掉之前手动启动的词典进程（之后交给系统托管）…"
    kill $ours 2>/dev/null
    sleep 1
    kill -9 $ours 2>/dev/null
  fi
}

if [ "$DRY" = "1" ]; then
  say "· 试运行（dry-run）：只生成配置，不改动系统"
else
  launchctl bootout "gui/$UID/$LABEL" >/dev/null 2>&1
  sleep 1
  free_port
fi

# ---------- 4. 生成 launchd 配置 ----------
mkdir -p "$LOG_DIR" || fail "无法创建目录 $LOG_DIR"
[ "$DRY" = "1" ] || mkdir -p "$HOME/Library/LaunchAgents" || fail "无法创建 $HOME/Library/LaunchAgents"
xml_escape() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>

    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>$(xml_escape "$APP_DIR/run.sh")</string>
        <string>--launchd-socket</string>
        <string>Listeners</string>
        <string>--idle-exit</string>
        <string>$IDLE</string>
        <string>--no-browser</string>
    </array>

    <key>WorkingDirectory</key>
    <string>$(xml_escape "$APP_DIR")</string>

    <!-- 关键部分：由 launchd 常驻监听端口，有连接才拉起上面的命令 -->
    <key>Sockets</key>
    <dict>
        <key>Listeners</key>
        <dict>
            <key>SockNodeName</key>
            <string>$HOST</string>
            <key>SockServiceName</key>
            <string>$PORT</string>
            <key>SockType</key>
            <string>stream</string>
            <key>SockFamily</key>
            <string>IPv4</string>
        </dict>
    </dict>

    <!-- 按需启动：不常驻、不随登录启动 -->
    <key>KeepAlive</key>
    <false/>

    <key>ThrottleInterval</key>
    <integer>5</integer>

    <key>StandardOutPath</key>
    <string>$(xml_escape "$LOG_FILE")</string>
    <key>StandardErrorPath</key>
    <string>$(xml_escape "$LOG_FILE")</string>

    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
        <key>PYTHONUNBUFFERED</key>
        <string>1</string>
    </dict>
</dict>
</plist>
PLIST_EOF

plutil -lint "$PLIST" >/dev/null 2>&1 || fail "生成的配置格式有误：$PLIST"

if [ "$DRY" = "1" ]; then
  say "· 生成的配置：$PLIST"
  say "----------------------------------------"
  cat "$PLIST"
  say "----------------------------------------"
  say "（dry-run 结束，没有安装）"
  exit 0
fi

# ---------- 5. 交给 launchd ----------
launchctl bootstrap "gui/$UID" "$PLIST" 2>&1 | grep -v '^$'
if ! launchctl print "gui/$UID/$LABEL" >/dev/null 2>&1; then
  say ""
  say "launchctl 没能加载这个服务。可能的原因："
  say "  · 端口 $PORT 被占用（试试 KIDDICT_PORT=8888 重新双击）"
  say "  · 系统权限问题"
  fail "加载失败"
fi

# ---------- 6. 真刀真枪试一次 ----------
say "· 正在测试（第一次会冷启动 python，约 1 秒）…"
URL="http://127.0.0.1:$PORT/"
ok=0
for i in $(seq 1 20); do
  if curl -fsS --max-time 3 "$URL" -o /dev/null 2>/dev/null; then ok=1; break; fi
  sleep 0.5
done

if [ "$ok" -eq 1 ]; then
  PID_NOW=$(launchctl print "gui/$UID/$LABEL" 2>/dev/null | awk '/^\tpid = /{print $3}')
  say "✓ 服务已就绪，测试通过（python 进程 pid=${PID_NOW:-?}）"
else
  say "✗ 测试请求失败，日志末尾："
  tail -n 20 "$LOG_FILE" 2>/dev/null
  fail "服务没起来"
fi

say ""
say "----------------------------------------"
say "  装好了。把这个地址加进浏览器收藏夹："
say ""
say "      $URL"
say ""
say "  以后点它就行：没运行时系统会先把词典拉起来再打开页面。"
say "  空闲 $IDLE 秒后词典会自动退出，不占内存。"
say ""
say "  查看状态：launchctl print gui/$UID/$LABEL"
say "  想取消：  双击「卸载自动启动.command」"
say "----------------------------------------"
if [ -t 0 ]; then read -r -p "按回车键关闭…" _ || true; fi
exit 0