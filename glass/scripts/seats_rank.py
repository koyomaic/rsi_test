#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""seats_rank.py — 99期货持仓排行确定性解析（玻璃多/空会员席位；替代整页 webfetch×N）

用法：
  python3 glass/scripts/seats_rank.py            # 最新一期（多/空 TOP8 + 增减合计）
  python3 glass/scripts/seats_rank.py --top 20   # TOP20
缓存 glass/data-cache/seats-fetch-YYYYMMDD.html（按抓取日幂等）。
口径提示：页面多列「增减」存在口径矛盾（历史教训，见 performance notes 2026-12-03）——
脚本原样输出各会员增减列 + 合计，不做口径取舍；口径选择由研究员按既有裁定处理并披露。
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import lib_glass as L  # noqa: E402

URL = "https://www.99qh.com/data/positionRanking?productId=50&contract=%E7%8E%BB%E7%92%83"
HEADERS = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
           "Referer": "https://www.99qh.com/data/positionRanking"}


def strip_tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def parse_tables(html, heading, n):
    """取 heading 之后第一张表的行 → [{member, vol, chg, net}]"""
    pos = html.find(heading)
    if pos < 0:
        return []
    seg = html[pos:]
    m = re.search(r"<table.*?</table>", seg, re.S | re.I)
    if not m:
        return []
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S | re.I):
        tds = [strip_tags(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[d]>", tr, re.S | re.I)]
        if len(tds) >= 4 and tds[0] and not tds[0].startswith("会员"):
            out.append({"member": tds[0], "vol": tds[1], "chg": tds[2], "net": tds[3]})
    return out[:n]


def num(x):
    try:
        return int(str(x).replace(",", "").replace("\\", ""))
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=8)
    args = ap.parse_args()
    today = dt.date.today().strftime("%Y%m%d")
    cache = os.path.join(L.CACHE, f"seats-fetch-{today}.html")
    os.makedirs(L.CACHE, exist_ok=True)
    if os.path.exists(cache) and os.path.getsize(cache) > 2000:
        html = open(cache, "r", encoding="utf-8", errors="ignore").read()
        cached = True
    else:
        try:
            req = urllib.request.Request(URL, headers=HEADERS)
            html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "ignore")
        except Exception as e:
            print(json.dumps({"error": f"99qh 不可得: {type(e).__name__}"}, ensure_ascii=False),
                  file=sys.stderr)
            return 1
        if len(html) < 2000 or "多单持仓排行" not in html:
            print(json.dumps({"error": "99qh 页面结构异常（无多单持仓排行段）"}, ensure_ascii=False),
                  file=sys.stderr)
            return 1
        open(cache, "w", encoding="utf-8").write(html)
        cached = False
    longs = parse_tables(html, "多单持仓排行", args.top)
    shorts = parse_tables(html, "空单持仓排行", args.top)
    if not longs and not shorts:
        print(json.dumps({"error": "99qh 表解析为空（页面结构可能已变）"}, ensure_ascii=False),
              file=sys.stderr)
        return 1
    sum_chg = lambda side: sum(filter(None, (num(r["chg"]) for r in side)))
    m = re.search(r"(\d{4}-\d{2}-\d{2})", strip_tags(html[:3000]))
    print(json.dumps({
        "source": URL, "cached": cached, "page_date_hint": m.group(1) if m else "未知",
        "long_top": longs, "short_top": shorts,
        "sum_long_chg": sum_chg(longs), "sum_short_chg": sum_chg(shorts),
        "net_chg_diff": sum_chg(longs) - sum_chg(shorts),
        "caveat": "页面增减列存在口径矛盾（历史已知）；合计按会员行原样求和，口径取舍由研究员裁定",
    }, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
