#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小小词典 · 本地版服务端（零第三方依赖）

启动:
    python3 app.py            # 打开 http://127.0.0.1:8765
    python3 app.py --port 9000 --no-browser

由 launchd 按需唤醒时（配合 --launchd-socket）：
    监听端口由 launchd 事先 bind 好，本进程只负责 accept —— 于是浏览器点
    收藏夹的 URL 时才拉起 python，没人用的时候进程可以自己退出。
"""

import argparse
import errno
import json
import os
import random
import re
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "data", "ecdict.db")
STATIC_DIR = os.path.join(BASE, "static")

HIGH = "\U0010FFFF"          # 前缀查询的字符串上界
CJK = re.compile(r"[\u3400-\u9fff]")

# 音标清洗与国际音标 (IPA) 规范化
_RE_CYRILLIC_SCHWA = re.compile(r"ә")
_RE_CYRILLIC_EPS = re.compile(r"[єε]")
_RE_BSLASH = re.compile(r"\\\\+:|\\\\+")
_RE_CARET = re.compile(r"\^")
_RE_COLON = re.compile(r"(?<=[a-zA-Zəɛɜɔɑɒuʊiɪʌ])\:")
_VOWELS = set("aeiouɑæɐɑːɒɔəeɪiːɪʊuːʌɜːɛøœʏ" + "əeioʊu")


def clean_phonetic(p: str) -> str:
    """修复历史数据中的坏字符并将老式 DJ 符号规范为现代国际音标 (IPA)。"""
    if not p:
        return ""
    p = p.strip()
    if (p.startswith("/") and p.endswith("/")) or (p.startswith("[") and p.endswith("]")):
        p = p[1:-1].strip()
    p = _RE_BSLASH.sub(lambda m: "ɜː" if ":" in m.group(0) else "ɜ", p)
    p = _RE_CARET.sub("ɡ", p)
    p = _RE_CYRILLIC_SCHWA.sub("ə", p)
    p = _RE_CYRILLIC_EPS.sub("ɛ", p)
    if "j" in p:
        chars = list(p)
        n = len(chars)
        for i in range(n):
            if chars[i] == "j":
                nxt = next((chars[k] for k in range(i + 1, n) if chars[k] not in " '.,ˈˌː"), None)
                if nxt is None or nxt not in _VOWELS:
                    chars[i] = "ʊ"
        p = "".join(chars)
    p = _RE_COLON.sub("ː", p)
    if p.startswith(".") or p.startswith(","):
        p = "ˌ" + p[1:]
    p = re.sub(r"(?<=[a-zA-Zəɛɜɔɑɒuʊiɪʌ])[.,](?=[a-zA-Zəɛɜɔɑɒuʊiɪʌˈ])", "ˌ", p)
    return p.replace("'", "ˈ").replace("әu", "əʊ").replace("əu", "əʊ").replace("ei", "eɪ").strip()


TAG_LABELS = [
    ("zk", "中考"), ("gk", "高考"), ("cet4", "四级"), ("cet6", "六级"),
    ("ky", "考研"), ("toefl", "托福"), ("ielts", "雅思"), ("gre", "GRE"),
]

FORM_LABELS = {
    "p": "过去式", "d": "过去分词", "i": "现在分词", "3": "第三人称单数",
    "r": "比较级", "t": "最高级", "s": "复数",
}

_local = threading.local()

# 最后一次收到请求的时间（monotonic 秒），给「空闲自动退出」用
_last_hit = time.monotonic()


def db():
    """每个线程一个连接，SQLite 打开几乎零成本。"""
    con = getattr(_local, "con", None)
    if con is None:
        from pathlib import Path
        db_uri = Path(DB_PATH).resolve().as_uri() + "?mode=ro"
        con = sqlite3.connect(db_uri, uri=True, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA cache_size=-32000")   # 32MB page cache
        con.execute("PRAGMA temp_store=MEMORY")
        _local.con = con
    return con


COLUMNS = ("word, phonetic, phonetic_us, phonetic_uk, definition, translation, pos, collins, oxford, "
           "tag, bnc, frq, exchange, detail, audio")


def row_to_entry(r):
    if r is None:
        return None
    e = dict(r)
    # 确保音标整洁规范
    if e.get("phonetic"):
        e["phonetic"] = clean_phonetic(e["phonetic"])
    e["forms"], e["relation"] = parse_forms(e.get("exchange") or "")
    e["tags"] = [zh for en, zh in TAG_LABELS if en in (e.get("tag") or "").split()]
    e["lemma"] = None
    return e


def parse_forms(exchange):
    """返回 (词形变化列表, 与原型的关系)。

    ECDICT 的 exchange 格式: p:perceived/d:perceived/3:perceives/i:perceiving
    另外 0:lemma 表示原型，1:x 表示"本词是原型的第 x 种变化形式"，例如
    gave 的 exchange 是 0:give/1:p，意思是 give 的过去式是 gave。
    """
    out, relation = [], None
    for part in exchange.split("/"):
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k, v = k.strip(), v.strip()
        if not v:
            continue
        if k == "0":
            out.append({"key": "0", "label": "原型", "word": v})
        elif k == "1":
            relation = {"key": v, "label": FORM_LABELS.get(v, "变化形式")}
        elif k in FORM_LABELS:
            out.append({"key": k, "label": FORM_LABELS[k], "word": v})
    order = {"0": -1, "s": 0, "3": 0, "i": 1, "p": 2, "d": 3, "r": 4, "t": 5}
    out.sort(key=lambda x: order.get(x["key"], 9))
    return out, relation


def fetch(con, word):
    return con.execute(
        "SELECT %s FROM entries WHERE wl = ?" % COLUMNS, (word.strip().lower(),)
    ).fetchone()


def gloss_of(r, limit=2):
    """取一句最短好读的释义，用做联想列表的一行说明。"""
    if r is None:
        return ""
    for field in ("translation", "definition"):
        text = (r[field] or "").strip()
        if not text:
            continue
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        lines = [ln for ln in lines if not ln.startswith("[网络]")] or lines
        if lines:
            return lines[0][:limit * 40]
    return ""


_POOL = None
_POOL_LOCK = threading.Lock()


def typo_pool(con):
    """常用词按「首字母 + 长度」分桶，拼写纠错时只扫相关的桶，几毫秒就能出结果。"""
    global _POOL
    if _POOL is None:
        with _POOL_LOCK:
            if _POOL is None:
                idx = {}
                for r in con.execute(
                    "SELECT word, rank FROM entries "
                    "WHERE rank < 50000 AND translation <> '' ORDER BY rank"
                ).fetchall():
                    w = r["word"].lower()
                    if len(w) < 3 or not w.isascii():
                        continue
                    idx.setdefault((w[0], len(w)), []).append(
                        (w, r["rank"] or 999999, r["word"])
                    )
                _POOL = idx
    return _POOL


def osa(a, b, maxd):
    """有界编辑距离（允许相邻字母互换），超过 maxd 立刻返回 maxd+1。"""
    la, lb = len(a), len(b)
    if abs(la - lb) > maxd:
        return maxd + 1
    prev2, prev = None, list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, prev2[j - 2] + 1)
            cur[j] = v
        if min(cur) > maxd:
            return maxd + 1
        prev2, prev = prev, cur
    return prev[lb]


def did_you_mean(con, q, limit=5):
    """拼错的时候给几个候选词。"""
    if len(q) < 3 or not q.isascii():
        return []
    maxd = 2 if len(q) >= 5 else 1
    idx = typo_pool(con)
    hits = []
    for ln in range(len(q) - maxd, len(q) + maxd + 1):
        for wl, rank, word in idx.get((q[0], ln), ()):
            d = osa(q, wl, maxd)
            if d <= maxd:
                hits.append((d, rank, word))
    hits.sort()
    return [h[2] for h in hits[:limit]]


def _like_rows(con, sql_where, arg, limit):
    return con.execute(
        "SELECT %s, rank FROM entries WHERE %s ORDER BY rank LIMIT ?" % (COLUMNS, sql_where),
        (arg, limit),
    ).fetchall()


# 中文释义里切分义项的分隔符，以及句首的词性标记（n. / a. / vt. …）
ZH_SPLIT = re.compile(r"[,，;；、/\n]+")
ZH_POS = re.compile(r"^\s*(?:[a-zA-Z]{1,6}\.)+\s*")
ZH_CANDIDATES = 400          # 先按词频取这么多候选，再重新打分


def zh_rank(con, term, limit):
    """中文反查：把释义切成义项，判断查询词是「独立义项」还是仅仅被包含。

    「家」的三种命中强弱：
        home   n. 家, 避难所        → 独立义项（最强）
        family n. 家庭, 家人        → 以它开头
        state  n. 州, 状态, 国家    → 只是「国家」里包含它（最弱）
    同分时按义项位置、再按词频排序，所以常用词仍然排前面。
    """
    candidates = con.execute(
        "SELECT %s, rank FROM entries WHERE translation LIKE ? AND rank < 80000 "
        "ORDER BY rank LIMIT ?" % COLUMNS,
        ("%" + term + "%", ZH_CANDIDATES),
    ).fetchall()

    hits = []
    for row in candidates:
        best = None
        for index, piece in enumerate(ZH_SPLIT.split(row["translation"] or "")):
            token = ZH_POS.sub("", piece).strip().strip("[]【】()（） \t")
            if not token:
                continue
            if token == term:
                strength = 0
            elif token.startswith(term):
                strength = 1
            elif term in token:
                strength = 2
            else:
                continue
            key = (strength, index, row["rank"] or 999999)
            if best is None or key < best[0]:
                best = (key, row)
        if best is not None:
            hits.append(best)

    hits.sort(key=lambda item: item[0])
    return [row for _, row in hits[:limit]]


def search(con, q, limit=30):
    q = q.strip()
    if not q:
        return {"q": q, "mode": "empty", "exact": None, "items": []}

    ql = q.lower()
    exact = fetch(con, ql)
    safe = ql.replace("%", "").replace("_", "")

    mode = "prefix"
    rows = con.execute(
        "SELECT %s, rank FROM entries WHERE wl >= ? AND wl < ? ORDER BY rank LIMIT ?" % COLUMNS,
        (ql, ql + HIGH, limit),
    ).fetchall()

    if not rows:
        # 去掉符号再比一次：long-time / long time / longtime 之间互通
        sw_key = "".join(ch for ch in ql if ch.isalnum())
        if sw_key:
            rows = con.execute(
                "SELECT %s, rank FROM entries WHERE sw >= ? AND sw < ? ORDER BY rank LIMIT ?" % COLUMNS,
                (sw_key, sw_key + HIGH, limit),
            ).fetchall()
            mode = "fuzzy"

    if not rows and CJK.search(ql):
        # 输入中文时反查。这里不能只让 SQL 做 LIKE + 按词频排序：
        #   · LIKE '%家%' 会把「国家」「大家」一起扫进来，NHS（国家医疗保健机构）
        #     这种条目反而排到最前面；
        #   · 而 home 的释义是「n. 家, 避难所」，"家" 才是它货真价实的义项。
        # 所以先按词频取一批候选，再在 Python 里按「义项」重新打分。
        rows = zh_rank(con, safe, limit)
        mode = "zh"
    elif not rows:
        # 拼错时给候选（先纠错，比全表模糊查找快得多）
        words = did_you_mean(con, ql)
        if words:
            rows = [r for r in (fetch(con, w) for w in words) if r is not None]
            mode = "typo"

    if not rows and len(ql) >= 2 and not CJK.search(ql):
        # 词中间的片段，比如 ango -> mango
        rows = _like_rows(con, "wl LIKE ? AND rank < 200000", "%" + safe + "%", limit)
        mode = "contains"

    items, seen = [], set()
    if exact is not None:
        items.append(summarize(exact))
        seen.add(exact["word"].lower())
    for r in rows:
        w = r["word"].lower()
        if w in seen:
            continue
        seen.add(w)
        items.append(summarize(r))
        if len(items) >= limit:
            break

    return {"q": q, "mode": mode, "exact": row_to_entry(exact), "items": items}


def summarize(r):
    p_us = (r["phonetic_us"] or "").strip() if "phonetic_us" in r.keys() else ""
    p_uk = (r["phonetic_uk"] or "").strip() if "phonetic_uk" in r.keys() else ""
    p_raw = (r["phonetic"] or "").strip() if "phonetic" in r.keys() else ""
    p_clean = clean_phonetic(p_raw) if p_raw else ""
    display_p = p_us or p_uk or p_clean
    return {
        "word": r["word"],
        "phonetic": display_p,
        "phonetic_us": p_us,
        "phonetic_uk": p_uk,
        "gloss": gloss_of(r),
        "tags": [zh for en, zh in TAG_LABELS if en in (r["tag"] or "").split()],
        "collins": r["collins"] or 0,
        "oxford": r["oxford"] or 0,
    }


def word_detail(con, w):
    r = fetch(con, w)
    if r is None:
        # 词形还原：gave -> give
        sw_key = "".join(ch for ch in w.lower() if ch.isalnum())
        if sw_key:
            r = con.execute(
                "SELECT %s FROM entries WHERE sw = ? ORDER BY rank LIMIT 1" % COLUMNS,
                (sw_key,),
            ).fetchone()
    if r is None:
        return None

    e = row_to_entry(r)

    lemma_word = ""
    for f in e["forms"]:
        if f["key"] == "0":
            lemma_word = f["word"]
    if lemma_word and lemma_word.lower() != e["word"].lower():
        lr = fetch(con, lemma_word)
        if lr is not None:
            p_us = (lr["phonetic_us"] or "").strip() if "phonetic_us" in lr.keys() else ""
            p_uk = (lr["phonetic_uk"] or "").strip() if "phonetic_uk" in lr.keys() else ""
            p_raw = (lr["phonetic"] or "").strip() if "phonetic" in lr.keys() else ""
            display_p = p_us or p_uk or clean_phonetic(p_raw)
            e["lemma"] = {
                "word": lr["word"],
                "phonetic": display_p,
                "phonetic_us": p_us,
                "phonetic_uk": p_uk,
                "gloss": gloss_of(lr),
            }

    # 同形异构：去掉符号后相同的其他写法（long-time / long time / longtime）
    sw_key = "".join(ch for ch in e["word"].lower() if ch.isalnum())
    e["variants"] = [
        {"word": x["word"], "phonetic": x["phonetic"] or ""}
        for x in con.execute(
            "SELECT word, phonetic FROM entries WHERE sw = ? AND wl <> ? ORDER BY rank LIMIT 8",
            (sw_key, e["word"].lower()),
        ).fetchall()
    ]
    return e


KID_WORDS = [
    "apple", "animal", "balloon", "bicycle", "butterfly", "castle", "cat",
    "dinosaur", "dolphin", "dragon", "elephant", "flower", "forest", "garden",
    "giraffe", "guitar", "island", "jungle", "kite", "lion", "moon", "mountain",
    "ocean", "penguin", "piano", "rainbow", "river", "rocket", "rain", "school",
    "ship", "snow", "star", "summer", "sun", "tiger", "train", "tree",
    "umbrella", "volcano", "whale", "winter", "zoo", "bird", "book", "cloud",
]


def random_word(con):
    """只抽具体名词（n. 打头、高频），孩子点开基本都看得懂。"""
    r = con.execute(
        "SELECT word FROM entries WHERE rank < 12000 AND translation LIKE 'n.%' "
        "AND collins >= 3 AND word GLOB '[a-z]*' AND wl NOT LIKE '% %' "
        "AND length(word) BETWEEN 3 AND 12 "
        "ORDER BY RANDOM() LIMIT 1"
    ).fetchone()
    return r["word"] if r else "apple"


def suggestions(con, limit=12):
    """首页的「从这里开始」，用一批孩子熟悉的词。"""
    out = []
    for w in KID_WORDS:
        r = fetch(con, w)
        if r is not None:
            out.append({"word": r["word"], "gloss": gloss_of(r)})
    random.shuffle(out)
    return out[:limit]


class Handler(BaseHTTPRequestHandler):
    server_version = "KidDict/1.0"

    def log_message(self, fmt, *args):
        if os.environ.get("KIDDICT_DEBUG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---------- 基础 ----------
    def _send(self, code, body, ctype="application/json; charset=utf-8", cache="no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    # ---------- 发音 ----------
    def _tts(self, word, voice, lang_type="us"):
        word = (word or "").strip()
        if os.environ.get("KIDDICT_TTS", "on").lower() in ("off", "0", "no", "false"):
            self._json({"ok": False, "error": "发音已关闭"}, 503)
            return
        if not word or len(word) > 64:
            self._json({"ok": False, "error": "缺少要读的单词"}, 400)
            return
        if CJK.search(word):
            # 中文交给浏览器自带的系统语音，本引擎只做英文
            self._json({"ok": False, "error": "中文内容请用系统语音", "fallback": "speechSynthesis"}, 415)
            return
        try:
            import tts_engine
            audio, hit = tts_engine.cached(word, voice or None, lang_type=lang_type)
        except Exception as exc:  # noqa: BLE001  —— 没装引擎/合成失败都退回系统语音
            self._json({"ok": False, "error": str(exc), "fallback": "speechSynthesis"}, 503)
            return
        self._send(200, audio, "audio/wav",
                   cache="public, max-age=31536000, immutable" if hit else "public, max-age=31536000")

    # ---------- 路由 ----------
    def do_GET(self):
        global _last_hit
        _last_hit = time.monotonic()
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query)
        arg = lambda k, d="": (qs.get(k) or [d])[0]

        try:
            if path == "/api/search":
                self._json(search(db(), arg("q"), min(int(arg("limit", "30") or 30), 100)))
            elif path == "/api/word":
                w = arg("w").strip()
                e = word_detail(db(), w) if w else None
                self._json({"ok": e is not None, "entry": e}, 200 if e else 404)
            elif path == "/api/random":
                self._json({"word": random_word(db())})
            elif path == "/api/starter":
                self._json({"items": suggestions(db())})
            elif path == "/api/tts":
                self._tts(arg("w"), arg("v"), arg("type", "us"))
            elif path in ("/", "/index.html"):
                self._file("index.html")
            else:
                self._file(path.lstrip("/"))
        except BrokenPipeError:
            pass
        except Exception as exc:  # noqa: BLE001
            self._json({"ok": False, "error": str(exc)}, 500)

    def _file(self, rel):
        full = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(STATIC_DIR + os.sep) or not os.path.isfile(full):
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".ico": "image/x-icon",
            ".png": "image/png",
            ".woff2": "font/woff2",
        }.get(os.path.splitext(full)[1].lower(), "application/octet-stream")
        with open(full, "rb") as f:
            body = f.read()
        self._send(200, body, ctype, cache="no-cache")


def lan_ip():
    """拿到本机局域网 IP，方便 iPad / 手机访问。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def launchd_socket(name="Listeners"):
    """向 launchd 要回它替我们 bind + listen 好的那个 socket 的 fd。

    plist 里用 Sockets 键（而不是 --port）配置端口时，launchd 会一直替你
    监听：没人访问时 python 根本没在跑，浏览器一连上来才拉起本进程，并把
    监听 socket 交给它。这需要在 macOS 上调用 libSystem 的
    launch_activate_socket()，标准库没有封装，所以这里用 ctypes 直接调。
    """
    import ctypes
    import ctypes.util

    libc = ctypes.CDLL(ctypes.util.find_library("System") or "/usr/lib/libSystem.dylib",
                       use_errno=True)
    libc.launch_activate_socket.restype = ctypes.c_int
    libc.launch_activate_socket.argtypes = [
        ctypes.c_char_p,
        ctypes.POINTER(ctypes.POINTER(ctypes.c_int)),
        ctypes.POINTER(ctypes.c_size_t),
    ]
    libc.free.restype = None
    libc.free.argtypes = [ctypes.c_void_p]

    fds = ctypes.POINTER(ctypes.c_int)()
    count = ctypes.c_size_t(0)
    rc = libc.launch_activate_socket(name.encode("utf-8"), ctypes.byref(fds), ctypes.byref(count))
    if rc != 0:
        raise OSError(rc, "launch_activate_socket(%r) 调用失败 rc=%d；"
                          "请用 launchctl 加载 '%s' 这个 job 来启动" % (name, rc, name))
    try:
        if count.value < 1:
            raise OSError("launchd 没有返回任何 socket（count=0）")
        return fds[0]
    finally:
        libc.free(fds)


def systemd_socket():
    """若由 systemd socket activation 启动，返回它通过 fd 3 传入的监听 socket。"""
    pid = os.environ.get("LISTEN_PID")
    fds = os.environ.get("LISTEN_FDS")
    try:
        if pid and fds and int(pid) == os.getpid() and int(fds) >= 1:
            return socket.socket(fileno=3)
    except (ValueError, OSError):
        pass
    return None


def make_server(args):
    """普通模式自己 bind 端口；launchd / systemd 模式接管它们给的 socket。"""
    if not args.launchd_socket:
        sock = systemd_socket()
        if sock is not None:
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler, bind_and_activate=False)
            httpd.socket.close()
            httpd.socket = sock
            httpd.server_address = sock.getsockname()
            httpd.server_name = httpd.server_address[0]
            httpd.server_port = httpd.server_address[1]
            return httpd
        return ThreadingHTTPServer((args.host, args.port), Handler)

    fd = launchd_socket(args.launchd_socket)
    sock = socket.socket(fileno=fd)          # 接管 fd 的所有权，退出时随之关闭
    # 先建一个不 bind 的 server，再把它的 socket 换成 launchd 给的那个
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler, bind_and_activate=False)
    httpd.socket.close()
    httpd.socket = sock
    httpd.server_address = sock.getsockname()
    httpd.server_name = httpd.server_address[0]
    httpd.server_port = httpd.server_address[1]
    return httpd


def watch_idle(httpd, idle_seconds):
    """空闲太久就自己退出，把内存还给系统；下次点收藏夹 launchd 会再拉起。"""
    interval = max(5.0, min(30.0, idle_seconds / 4.0))
    while True:
        time.sleep(interval)
        if time.monotonic() - _last_hit >= idle_seconds:
            print("空闲 %d 秒，退出（下次打开网址会自动再起来）" % idle_seconds, flush=True)
            httpd.shutdown()      # 从别的线程调用，让 serve_forever 返回
            return


def main():
    ap = argparse.ArgumentParser(description="小小词典 · 本地版")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1", help="填 0.0.0.0 可以给局域网里的 iPad / 手机用")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--launchd-socket", metavar="NAME", default=None,
                    help="由 launchd 按需启动时使用：接管名为 NAME 的监听 socket（配合 plist 的 Sockets 键）")
    ap.add_argument("--idle-exit", type=int, default=0, metavar="SECONDS",
                    help="空闲多少秒后自动退出（0 = 不退出），仅用于 launchd 模式")
    args = ap.parse_args()

    if not os.path.exists(DB_PATH):
        sys.exit("找不到 data/ecdict.db，请先运行: python3 build_db.py")

    try:
        httpd = make_server(args)
    except OSError as exc:
        if args.launchd_socket:
            sys.exit("无法从 launchd 接管监听 socket：%s\n"
                     "这个参数只在 launchd 按需启动时使用；手动启动请去掉它。" % exc)
        if getattr(exc, "errno", None) == errno.EADDRINUSE:
            sys.exit("端口 %d 已经被占用了。\n"
                     "· 装过「安装自动启动.command」的话，端口由系统托管，"
                     "直接打开 http://127.0.0.1:%d/ 即可，不用再手动启动；\n"
                     "· 想自己另起一份：./run.sh --port 9000"
                     % (args.port, args.port))
        sys.exit("启动失败：%s" % exc)
    port = httpd.server_address[1]
    url = "http://127.0.0.1:%d/" % port
    print("小小词典已启动 →  %s" % url, flush=True)
    if not args.launchd_socket and args.host == "0.0.0.0":
        print("同一 Wi-Fi 下的设备可以访问 →  http://%s:%d/" % (lan_ip(), port), flush=True)
    print("按 Ctrl+C 退出", flush=True)

    try:
        import tts_engine
        info = tts_engine.status()
    except Exception:  # noqa: BLE001
        info = {"ok": False, "reason": "发音模块加载失败"}
    if info.get("ok"):
        print("发音引擎：Kokoro-82M / %s（%s）"
              % (info["voice"], os.path.basename(info["model"])), flush=True)
    else:
        print("发音引擎：未启用 —— %s" % info.get("reason"), flush=True)

    if args.idle_exit > 0:
        threading.Thread(target=watch_idle, args=(httpd, args.idle_exit), daemon=True).start()

    # 由 launchd 唤醒时浏览器已经在等着了，不用再弹一个窗口
    if not args.no_browser and not args.launchd_socket:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n再见 👋")


if __name__ == "__main__":
    main()