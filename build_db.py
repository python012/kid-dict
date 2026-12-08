#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 ECDICT 的 ecdict.csv 转成带索引的 SQLite 数据库。

用法:
    python3 build_db.py                 # 默认读 data/ecdict.csv，写 data/ecdict.db
    python3 build_db.py 输入.csv 输出.db
"""

import csv
import os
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
                "phonetic": (r.get("phonetic") or "").strip(),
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
                i, row["word"], row["wl"], row["phonetic"], row["definition"],
                row["translation"], row["pos"], row["collins"], row["oxford"],
                row["tag"], row["bnc"], row["frq"], row["exchange"],
                row["detail"], row["audio"], row["sw"], row["rank"],
            )

    con.executemany(
        "INSERT INTO entries (id, word, wl, phonetic, definition, translation, pos,"
        " collins, oxford, tag, bnc, frq, exchange, detail, audio, sw, rank)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        gen(),
    )
    con.executescript(INDEXES)
    con.executescript("PRAGMA optimize; ANALYZE;")
    con.commit()
    con.close()

    size = os.path.getsize(DST) / 1024 / 1024
    print(f"读取 {total} 行，去重后 {len(rows)} 词条")
    print(f"写入 {DST}  ({size:.1f} MB)，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()