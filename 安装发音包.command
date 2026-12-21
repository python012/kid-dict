#!/bin/bash
# ---------------------------------------------------------------
#  双击这个文件 → 装上开源神经网络语音合成发音（Kokoro-82M）
#
#  为什么要装：浏览器自带的语音合成音色取决于系统里有什么，Chrome 在
#  macOS 上经常拿中文语音念英文，很难听。换成 Kokoro-82M（Apache-2.0，
#  纯离线，CPU 就能跑的 82M 小模型）之后是地道的美式发音。
#
#  会做三件事：
#    1. 在项目里建 .venv（不动系统 python）
#    2. 装 kokoro-onnx
#    3. 下载模型（默认 fp32 310MB；KIDDICT_TTS_MODEL=int8 则 88MB）
#
#  想换音色：KIDDICT_VOICE=am_michael ./安装发音包.command
# ---------------------------------------------------------------
set -uo pipefail

cd "$(dirname "$0")" || exit 1
APP_DIR="$(pwd)"
MODEL_DIR="$APP_DIR/data/models"
BASE_URL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
KIND="${KIDDICT_TTS_MODEL:-fp32}"
case "$KIND" in
  int8) MODEL_FILE="kokoro-v1.0.int8.onnx" ;;
  *)    KIND="fp32"; MODEL_FILE="kokoro-v1.0.onnx" ;;
esac

say()  { printf '%s\n' "$*"; }
fail() { say ""; say "✗ $*"; say ""; [ -t 0 ] && read -r -p "按回车键关闭…" _ || true; exit 1; }
trap 'rc=$?; if [ "$rc" -ne 0 ]; then say ""; say "安装没有完成（退出码 $rc）"; [ -t 0 ] && read -r -p "按回车键关闭…" _ || true; fi' EXIT

say "小小词典 · 安装开源神经网络语音合成发音（Kokoro-82M / Apache-2.0 / 全离线）"
say "----------------------------------------------------------------"
say "音色：${KIDDICT_VOICE:-af_heart}（美式女声）  模型：$KIND（$MODEL_FILE）"
say ""

# ---------- 1. venv ----------
if [ ! -x ".venv/bin/python" ]; then
  say "· 正在创建 .venv（项目内，不动系统 Python）…"
  python3 -m venv .venv || fail "创建 venv 失败，请确认已安装 python3"
else
  say "· .venv 已存在，复用"
fi
PY="$APP_DIR/.venv/bin/python"
"$PY" -V | sed 's/^/· Python: /'

# ---------- 2. 依赖 ----------
say "· 正在安装依赖（约 50MB，第一次会慢一点）…"
if [ -f requirements.txt ]; then
  "$PY" -m pip install -q --upgrade -r requirements.txt 2>&1 | grep -vE "^\s*$|notice" | tail -3
else
  "$PY" -m pip install -q --upgrade kokoro-onnx 2>&1 | grep -vE "^\s*$|notice" | tail -3
fi
"$PY" -c "import kokoro_onnx, onnxruntime" 2>/dev/null || fail "依赖安装失败（requirements.txt）"
say "· 依赖装好了（按 requirements.txt 锁定的版本）"

# ---------- 3. 模型 ----------
mkdir -p "$MODEL_DIR" || fail "无法创建 $MODEL_DIR"
fetch() {
  local url="$1" out="$2" need="$3"
  if [ -f "$out" ] && [ "$(stat -f%z "$out" 2>/dev/null || echo 0)" -gt "$need" ]; then
    say "· 已存在：$(basename "$out")"
    return 0
  fi
  say "· 下载 $(basename "$out") …"
  curl -L --fail --progress-bar -o "$out.part" "$url" || fail "下载失败：$url"
  mv "$out.part" "$out"
}
fetch "$BASE_URL/$MODEL_FILE" "$MODEL_DIR/$MODEL_FILE" 50000000
fetch "$BASE_URL/voices-v1.0.bin" "$MODEL_DIR/voices-v1.0.bin" 20000000

# ---------- 4. 试一句 ----------
say "· 试合成一个词（第一次要加载模型，约 2 秒）…"
TEST_OUT=$("$PY" - <<'PY' 2>/dev/null
import sys, time
sys.path.insert(0, ".")
import tts_engine
t = time.time()
data, hit = tts_engine.cached("butterfly")
open("/tmp/kiddict_say.wav", "wb").write(data)
print("%.2f|%d" % (time.time() - t, len(data)))
PY
)
[ -n "$TEST_OUT" ] || fail "试合成失败，看看上面有没有报错"
say "✓ 成功：$(echo "$TEST_OUT" | cut -d'|' -f1) 秒，$(echo "$TEST_OUT" | cut -d'|' -f2) 字节"
if command -v afplay >/dev/null 2>&1; then
  say "· 试听一下（butterfly）…"
  afplay /tmp/kiddict_say.wav 2>/dev/null || true
fi

# ---------- 5. 让系统服务也用上新引擎 ----------
if [ -f "$HOME/Library/LaunchAgents/local.kiddict.server.plist" ]; then
  say ""
  say "· 检测到「按需启动」已安装，正在把它切到新引擎（会短暂重启服务）…"
  ./安装自动启动.command </dev/null 2>&1 | grep -E 'Python:|测试通过|失败' | sed 's/^/  /'
fi

say ""
say "----------------------------------------------------------------"
say "  装好了。打开 http://127.0.0.1:8765/ 查个词，点 🔊 听听。"
say ""
say "  换音色（改完重新双击本文件即可）："
say "      KIDDICT_VOICE=am_michael ./安装发音包.command   # 美式男声"
say "      KIDDICT_VOICE=af_bella  ./安装发音包.command    # 美式女声"
say "  想回退到系统语音：KIDDICT_TTS=off ./安装自动启动.command"
say "----------------------------------------------------------------"
[ -t 0 ] && read -r -p "按回车键关闭…" _ || true
exit 0