#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 ECDICT 的 ecdict.csv 转成带索引的 SQLite 数据库。

用法:
    python3 build_db.py                 # 默认读 data/ecdict.csv，写 data/ecdict.db
    python3 build_db.py 输入.csv 输出.db
"""

import csv
import os
import re
import sqlite3
import sys
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "data", "ecdict.csv")
DST = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, "data", "ecdict.db")

SCHEMA = """
DROP TABLE IF EXISTS entries;
CREATE TABLE entries (
    id          INTEGER PRIMARY KEY,
    word        TEXT NOT NULL,
    wl          TEXT NOT NULL,          -- lower(word)，查词主键
    phonetic    TEXT,
    phonetic_us TEXT,                   -- 美式标准 IPA
    phonetic_uk TEXT,                   -- 英式标准 IPA
    definition  TEXT,
    translation TEXT,
    pos         TEXT,
    collins     INTEGER DEFAULT 0,
    oxford      INTEGER DEFAULT 0,
    tag         TEXT,
    bnc         INTEGER DEFAULT 0,
    frq         INTEGER DEFAULT 0,
    exchange    TEXT,
    detail      TEXT,
    audio       TEXT,
    sw          TEXT,                   -- 去符号小写，模糊匹配用
    rank        INTEGER                 -- 词频排名，越小越常用
);
"""

INDEXES = """
CREATE UNIQUE INDEX ux_wl   ON entries(wl);
CREATE INDEX        ix_sw   ON entries(sw);
CREATE INDEX        ix_rank ON entries(rank);
"""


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


def normalize_espeak_ipa(p: str, lang: str = "us") -> str:
    if not p:
        return ""
    p = p.strip().replace("ɹ", "r").replace("ɾ", "t").replace("ɚ", "ər").replace("ᵻ", "ɪ").replace("ɐ", "ə")
    if lang == "gb":
        p = re.sub(r"a(?![ɪʊː])", "æ", p)
    m = re.match(r"^([b-df-zɡʃʒθðŋ]+)ˈ", p)
    if m:
        c = m.group(1)
        p = "ˈ" + c + p[len(c) + 1:]
    m2 = re.match(r"^([b-df-zɡʃʒθðŋ]+)ˌ", p)
    if m2:
        c = m2.group(1)
        p = "ˌ" + c + p[len(c) + 1:]
    return p.strip()


def try_generate_ipa(db_path: str) -> None:
    """若当前运行环境安装了发音引擎组件，则自动为常用词补齐高精度英美双音标。"""
    try:
        import espeakng_loader
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
        from phonemizer.backend import EspeakBackend

        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        be_us = EspeakBackend("en-us", preserve_punctuation=True, with_stress=True)
        be_gb = EspeakBackend("en-gb", preserve_punctuation=True, with_stress=True)
    except Exception:
        return

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute("""
        SELECT id, word FROM entries
        WHERE (rank < 100000 OR (tag IS NOT NULL AND tag <> '') OR (phonetic IS NOT NULL AND phonetic <> ''))
          AND word GLOB '[a-zA-Z]*' AND word NOT LIKE '% %'
          AND (phonetic_us IS NULL OR phonetic_us = '')
        ORDER BY rank ASC
    """)
    rows = cur.fetchall()
    if not rows:
        con.close()
        return

    print(f"检测到发音引擎组件，正在为 {len(rows):,} 个单词生成现代英/美双音标…")
    batch_size = 2000
    batch = []
    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        words = [r[1] for r in chunk]
        try:
            us_list = be_us.phonemize(words)
            gb_list = be_gb.phonemize(words)
        except Exception:
            continue
        for (r_id, _), u, g in zip(chunk, us_list, gb_list):
            batch.append((normalize_espeak_ipa(u, "us"), normalize_espeak_ipa(g, "gb"), r_id))
        if len(batch) >= 10000:
            cur.executemany("UPDATE entries SET phonetic_us = ?, phonetic_uk = ? WHERE id = ?", batch)
            con.commit()
            batch.clear()
    if batch:
        cur.executemany("UPDATE entries SET phonetic_us = ?, phonetic_uk = ? WHERE id = ?", batch)
        con.commit()
    con.close()
    print("✓ 英美双音标自动补全完成")


def strip_word(s: str) -> str:
    """与 ECDICT 的 stripword 一致：去掉非字母数字字符并转小写。"""
    return "".join(ch for ch in s if ch.isalnum()).lower()


def clean(s: str) -> str:
    """CSV 里用字面量 \\n 表示换行，这里还原成真换行。"""
    if not s:
        return ""
    return s.replace("\\n", "\n").strip()


def to_int(s: str) -> int:
    try:
        return int(s)
    except (TypeError, ValueError):
        return 0


def main() -> None:
    if not os.path.exists(SRC):
        sys.exit(f"找不到源文件: {SRC}")

    t0 = time.time()
    rows = {}          # wl -> row dict，用于去重（同名单词保留信息更全的）
    total = 0

    with open(SRC, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            word = (r.get("word") or "").strip()
            if not word:
                continue
            wl = word.lower()
            if not wl:
                continue

            bnc = to_int(r.get("bnc") or 0)
            frq = to_int(r.get("frq") or 0)
            cands = [n for n in (bnc, frq) if n > 0]
            rank = min(cands) if cands else 999999

            row = {
                "word": word,
                "wl": wl,
                "phonetic": clean_phonetic(r.get("phonetic") or ""),
                "definition": clean(r.get("definition")),
                "translation": clean(r.get("translation")),
                "pos": (r.get("pos") or "").strip(),
                "collins": to_int(r.get("collins") or 0),
                "oxford": to_int(r.get("oxford") or 0),
                "tag": (r.get("tag") or "").strip(),
                "bnc": bnc,
                "frq": frq,
                "exchange": (r.get("exchange") or "").strip(),
                "detail": (r.get("detail") or "").strip(),
                "audio": (r.get("audio") or "").strip(),
                "sw": strip_word(word),
                "rank": rank,
            }
            total += 1

            old = rows.get(wl)
            if old is None:
                rows[wl] = row
                continue
            # 去重：优先有中文释义 / 有英文释义 / 词频更高的那条
            score = lambda x: (
                bool(x["translation"]),
                bool(x["definition"]),
                # 大小写冲突时优先小写词条（查 app 应该出 app，而不是缩写 APP）
                not x["word"].isupper(),
                -x["rank"],
                len(x["translation"]),
            )
            if score(row) > score(old):
                rows[wl] = row

    if os.path.exists(DST):
        os.remove(DST)

    con = sqlite3.connect(DST)
    con.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
    con.executescript(SCHEMA)

    def gen():
        for i, row in enumerate(rows.values(), 1):
            yield (
                i, row["word"], row["wl"], row["phonetic"], None, None,
                row["definition"], row["translation"], row["pos"], row["collins"],
                row["oxford"], row["tag"], row["bnc"], row["frq"], row["exchange"],
                row["detail"], row["audio"], row["sw"], row["rank"],
            )

    con.executemany(
        "INSERT INTO entries (id, word, wl, phonetic, phonetic_us, phonetic_uk, definition, translation, pos,"
        " collins, oxford, tag, bnc, frq, exchange, detail, audio, sw, rank)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        gen(),
    )
    con.executescript(INDEXES)
    con.executescript("PRAGMA optimize; ANALYZE;")
    con.commit()
    con.close()

    size = os.path.getsize(DST) / 1024 / 1024
    print(f"读取 {total} 行，去重后 {len(rows)} 词条")
    print(f"写入 {DST}  ({size:.1f} MB)，耗时 {time.time() - t0:.1f}s")

    # 尝试自动补全英美标准音标（可选）
    try_generate_ipa(DST)


if __name__ == "__main__":
    main()