#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小小词典 · 本地神经网络语音合成发音引擎（Kokoro-82M / Apache-2.0 / 纯离线）

为什么不用浏览器自带的 speechSynthesis：
    音色完全取决于系统里装了哪些语音。Chrome 在 macOS 上经常会拿中文语音去念
    英文，或者退回到很老的合成音，听起来很怪，而且各家浏览器表现还不一致。

这里换成 Kokoro-82M：82M 参数、Apache-2.0 许可、完全离线、CPU 就能跑。
美式女声 af_heart 是同尺寸开源模型里公认最自然的之一（模型卡给的评级是 A）。

依赖和模型放在项目里（见「安装发音包.command」）。没装也不影响用词典：
app.py 的 /api/tts 会返回 503，前端自动退回系统语音。

性能提示：
    phonemizer 的顶层 phonemize() 每次调用都会新建一个 EspeakBackend（约 1 秒），
    而 kokoro_onnx 每次都走这条路。这里在 _patch_phonemizer() 里复用同一个
    EspeakBackend，单个单词的合成从 1.5 秒降到 0.37 秒，音素输出完全一致。
"""

import hashlib
import os
import threading

BASE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE, "data", "models")
CACHE_DIR = os.path.join(BASE, "data", "tts-cache")

VOICES_FILE = "voices-v1.0.bin"
MODEL_FILES = {
    "fp32": "kokoro-v1.0.onnx",        # 310MB，音质最好
    "int8": "kokoro-v1.0.int8.onnx",   # 88MB，省内存，音质略有损失
}

DEFAULT_VOICE = "af_heart"             # 默认美式女声
DEFAULT_VOICE_US = "af_heart"          # 美式女声
DEFAULT_VOICE_UK = "bf_emma"           # 英式女声（清晰温和，适合儿童教学）
DEFAULT_SPEED = 0.92                   # 给小孩听，稍微放慢一点
MAX_CACHE_FILES = 5000                 # 缓存文件上限，超了按最久未用清理

_lock = threading.Lock()               # 加载 & 合成的串行锁
_engine = None
_writes = 0


class TTSError(Exception):
    """发音引擎不可用（没装依赖 / 没下模型 / 合成失败）。"""


def model_kind():
    return os.environ.get("KIDDICT_TTS_MODEL", "fp32")


def model_path():
    return os.path.join(MODEL_DIR, MODEL_FILES.get(model_kind(), MODEL_FILES["fp32"]))


def voice_name(lang_type="us"):
    if lang_type in ("uk", "gb", "en-gb"):
        return os.environ.get("KIDDICT_VOICE_UK", DEFAULT_VOICE_UK)
    return os.environ.get("KIDDICT_VOICE_US") or os.environ.get("KIDDICT_VOICE", DEFAULT_VOICE_US)


def speed():
    try:
        value = float(os.environ.get("KIDDICT_TTS_SPEED", DEFAULT_SPEED))
    except ValueError:
        return DEFAULT_SPEED
    return min(max(value, 0.5), 2.0)


def status():
    """不加载模型，只判断「能不能用」，给 /api/tts 和启动日志用。"""
    import importlib.util

    if importlib.util.find_spec("kokoro_onnx") is None:
        return {"ok": False, "reason": "没有安装 kokoro-onnx（双击「安装发音包.command」）"}
    if not os.path.isfile(model_path()):
        return {"ok": False, "reason": "找不到模型 %s（双击「安装发音包.command」）" % model_path()}
    if not os.path.isfile(os.path.join(MODEL_DIR, VOICES_FILE)):
        return {"ok": False, "reason": "找不到 voices-v1.0.bin"}
    return {"ok": True, "model": model_path(), "voice": voice_name()}


def _patch_phonemizer(kokoro):
    """把常驻的 EspeakBackend 塞进 tokenizer，省掉每次 1 秒的重复初始化。"""
    from phonemizer.backend import EspeakBackend

    backend_us = EspeakBackend("en-us", preserve_punctuation=True, with_stress=True)
    backend_gb = EspeakBackend("en-gb", preserve_punctuation=True, with_stress=True)
    vocab = kokoro.tokenizer.vocab

    def phonemize(text, lang="en-us", norm=True):
        if norm:
            text = text.strip()
        backend = backend_gb if lang in ("en-gb", "gb", "uk") else backend_us
        phonemes = backend.phonemize([text])[0]
        return "".join(p for p in phonemes if p in vocab).strip()

    kokoro.tokenizer.phonemize = phonemize


def _load():
    """懒加载：第一次要发音时才把 300MB 模型读进来（约 0.4 秒）。"""
    global _engine
    if _engine is not None:
        return _engine
    with _lock:
        if _engine is not None:
            return _engine

        info = status()
        if not info["ok"]:
            raise TTSError(info["reason"])

        try:
            import onnxruntime as rt
            from kokoro_onnx import Kokoro
        except ImportError as exc:  # 依赖没装全
            raise TTSError("发音依赖不完整：%s" % exc) from exc

        options = rt.SessionOptions()
        options.intra_op_num_threads = min(8, os.cpu_count() or 4)
        options.inter_op_num_threads = 1
        session = rt.InferenceSession(
            model_path(), sess_options=options, providers=["CPUExecutionProvider"]
        )
        engine = Kokoro.from_session(session, os.path.join(MODEL_DIR, VOICES_FILE))
        _patch_phonemizer(engine)
        _engine = engine
        return engine


def _cache_path(text, voice):
    key = hashlib.sha1(("%s|%s|%s" % (voice, speed(), text.lower())).encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, key[:20] + ".wav")


def _prune():
    """缓存太多时按最久未用清掉一批，避免无限长胖。"""
    global _writes
    _writes += 1
    if _writes % 50:
        return
    try:
        files = [e for e in os.scandir(CACHE_DIR) if e.is_file()]
    except OSError:
        return
    if len(files) <= MAX_CACHE_FILES:
        return
    files.sort(key=lambda e: e.stat().st_mtime)
    for entry in files[:1000]:
        try:
            os.remove(entry.path)
        except OSError:
            pass


def _to_wav(samples, rate):
    import io
    import wave

    import numpy as np

    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def synthesize(text, voice=None, lang_type=None):
    """合成一段音频，返回 WAV 字节。"""
    text = (text or "").strip()[:200]
    if not text:
        raise TTSError("空的发音内容")

    engine = _load()
    if not voice:
        voice = voice_name(lang_type or "us")

    # 根据音色或语言参数自动选择对应模型语言
    is_uk = (lang_type in ("uk", "gb", "en-gb")) or (voice.startswith("b"))
    lang = "en-gb" if is_uk else "en-us"

    with _lock:                      # espeak 后端不是线程安全的，串行调用
        try:
            samples, rate = engine.create(text, voice=voice, speed=speed(), lang=lang)
        except AssertionError as exc:  # 不认识的音色名
            raise TTSError("音色 %r 不可用：%s" % (voice, exc)) from exc
    return _to_wav(samples, rate)


def cached(text, voice=None, lang_type=None):
    """优先读磁盘缓存；返回 (wav 字节, 是否命中缓存)。"""
    if not voice:
        voice = voice_name(lang_type or "us")
    path = _cache_path(text, voice)

    if os.path.isfile(path):
        try:
            with open(path, "rb") as f:
                data = f.read()
            if data:
                os.utime(path, None)      # 记为最近使用，供清理排序
                return data, True
        except OSError:
            pass

    data = synthesize(text, voice=voice, lang_type=lang_type)

    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)           # 原子写，两个请求同时来也不会读到半截
    except OSError:
        pass
    _prune()
    return data, False