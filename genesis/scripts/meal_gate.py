#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""meal_gate.py — 豆粕（meal-researcher）三道关的唯一执行入口（确定性脚本）

另写、additive（meal/README.md「已知缺口」处方；2026-12-19 用户批准接入）：镜像
genesis/scripts/deploy.py 的命令面与判定规则，但不 import 也不改动 deploy.py /
gate_lib.py / north_star.py（glass 判定链保护）。数据层换成 meal/scripts/lib_meal.py
（15 列台账与 lib_glass 同构），版本登记共用 genesis/registry.json 的 meal-researcher
键，影子证据独立落在 genesis/shadow-meal/；影子工作区路径只从环境变量
MEAL_SHADOW_HOME 读取（公开仓不写死本机路径）。

子命令（均在仓库内任意目录执行；输出一行 JSON）：
  status                                   现役版本、北极星、在岗关与影子关现状（只读）
  judge                                    在岗关 + 影子关判定；自动执行回滚 / 转正 / 淘汰，并镜像影子台账
  verify [--repair]                        现役文件与登记存档是否一致；--repair 不一致即恢复并留证
  rollback [--reason T]                    人工把现役版本回退到父版本
  demote --hypothesis T [--since D]        现役版本退回影子对照，父版本复任
  shadow-enqueue --file F --hypothesis T   候选草稿排进影子队列（同时只测一个）
  shadow-start [--auto | --file F --hypothesis T [--version N] [--since D]]
  shadow-prepare                           每晚影子研判前的准备：同步副本，给出今晚的目标日与结算截止日
  shadow-skip --date D --reason T          记下调度器跳过的目标日（对照时两侧一并剔除）
  shadow-drop [版本] --reason T            放弃在测候选
  diff --candidate F                       评估员用的确定性比对（只读）
  lint                                     台账 / 指标 / 日报格式校验（转调 meal/scripts/lint_meal.py）
  fingerprint [--save F] [--compare F]     主仓库内容指纹（调度脚本用来发现影子会话改动了主仓库）

未移植 fix-apply（修复关）：豆粕规格故障先走人工 rollback / demote；玻璃式故障记录
核实体系（genesis/fix/）待豆粕出现第一例可核实的真实故障再立项。

三道关的共同底线（同 glass）：「三、结算规则」「六、硬边界」两个冻结段逐字不变；
frontmatter 里 permissions 之外逐字不变；权限只许在 meal/ 范围内新增放行或收紧，
不得删除拒绝规则。判定阈值与 genesis/goals.md 现行一致。
"""
import argparse
import datetime as dt
import difflib
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # 公开仓：不在 genesis/scripts/ 下留 __pycache__
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "meal", "scripts"))
import lib_meal as L  # noqa: E402

AGENT_ID = "meal-researcher"
ACTIVE_FILE = os.path.join(REPO, ".opencode", "agents", AGENT_ID + ".md")
REGISTRY = os.path.join(REPO, "genesis", "registry.json")
VARIANTS = os.path.join(REPO, "genesis", "variants")
# 关卡证据目录（状态、队列、判定、跳过记录、影子台账镜像）——与 glass 的 genesis/shadow/
# 平行、互不干涉。环境变量 MEAL_GATE_STATE_DIR 只供演练把证据改落到别处，正式运行不设。
SHADOW_DIR = os.environ.get("MEAL_GATE_STATE_DIR") or os.path.join(REPO, "genesis", "shadow-meal")
if os.path.abspath(SHADOW_DIR) == REPO or (os.path.abspath(SHADOW_DIR).startswith(REPO + os.sep)
                                           and not os.path.abspath(SHADOW_DIR).startswith(os.path.join(REPO, "genesis") + os.sep)):
    raise SystemExit("关卡证据目录须位于仓库 genesis/ 之下，或仓库之外的演练目录")
STATE_FILE = os.path.join(SHADOW_DIR, "state.json")
QUEUE_FILE = os.path.join(SHADOW_DIR, "queue.jsonl")
VERDICTS_FILE = os.path.join(SHADOW_DIR, "verdicts.jsonl")
SKIPS_FILE = os.path.join(SHADOW_DIR, "skips.jsonl")
JOURNAL = os.path.join(REPO, "meal", "journal.md")
PERF = os.path.join(REPO, "meal", "performance.json")
DAILY_DIR = os.path.join(REPO, "meal", "daily")
TAG = "【豆粕】"

SHADOW_SPEC = os.path.join(".opencode", "agents", AGENT_ID + ".md")
# 每晚从主仓库复制到影子工作区的参照物。一律复制、不做符号链接：影子会话改不到主仓库。
# meal 没有 glass 的 research/skills/framework 参照物，只有脚本层、README 与取数缓存。
SYNC_ITEMS = ("meal/scripts", "meal/README.md", "meal/data-cache", "README.md", "agent-self-evolution.md")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")
GATE_LABEL = {"duty": "在岗关", "manual": "人工回滚", "demote": "退回影子"}

# 判定阈值（与 gate_lib.py / goals.md 现行一致）
MIN_ENTRIES = 20        # 影子候选：最少入场笔数
MIN_DAYS = 30           # 影子对照：最少交易日
MAX_DAYS = 60           # 影子对照：满 60 个交易日仍未转正即淘汰
MARGIN = 0.20           # 北极星差额门槛（相对现役）
DUTY_WINDOW = 20        # 在岗关：最近 20 笔入场合计亏损即回滚
TARGET_WIN_RATE = 0.85  # 达标线（保留）
TARGET_ENTRY_RATE = 0.80
ACTIVE_STATUSES = ("active", "probation")
MISSING_STREAK = 3      # 影子候选：连续 3 个对照日没出研判行 → 按不可靠淘汰
ZERO_ENTRY_DAYS = 10    # 影子候选：对照满 10 日仍零入场、而现役同期有入场 → 按无法取证淘汰
MAX_QUEUE = 3           # 影子队列：最多排 3 个未测候选
REVIEW_WIN = 10         # 强制复盘观察窗：最近 10 笔入场的胜率
REVIEW_RATE = 0.70      # 观察窗胜率低于此值即亮「强制复盘」

FROZEN_HEADINGS = ("三、结算规则", "六、硬边界")  # L0：任何一道关都不得改
DIRS = ("多", "空", "观望", "中性")
STATUSES = ("待结算", "已入场", "未触发", "观望", "数据缺失")


# ---------- 基础 ----------
def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))


def fail(msg, code=1, **extra):
    emit(dict({"ok": False, "error": msg}, **extra))
    sys.exit(code)


def now_iso():
    return dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def today():
    return dt.date.today().isoformat()


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:  # 不做换行转换，保证比对逐字
        return fh.read()


def write_text(path, text):
    """整文件原子写入（先写临时文件再替换），目录不存在自动建"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def write_jsonl(path, items):
    write_text(path, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items))


def append_jsonl(path, item):
    # write_text 无 append 模式：读全量、追加、整体重写（这些文件都很小）
    items = read_jsonl(path)
    items.append(item)
    write_jsonl(path, items)


def repo_path(rel):
    p = os.path.normpath(os.path.join(REPO, rel))
    if not p.startswith(REPO + os.sep):
        raise ValueError(f"路径越出仓库：{rel}")
    return p


def rel_path(path):
    return os.path.relpath(path, REPO).replace(os.sep, "/")


def norm_day(s):
    return L.norm_date(s)


def row_date(r):
    return norm_day(r["cells"][L.C_DATE])


# ---------- registry ----------
def load_registry():
    return load_json(REGISTRY, {"schema": "genesis.registry/1", "note": "", "updated_at": "", "agents": {}, "assets": {}})


def save_registry(reg):
    reg["updated_at"] = today()
    write_text(REGISTRY, json.dumps(reg, ensure_ascii=False, indent=2) + "\n")


def records(reg):
    return reg.setdefault("agents", {}).setdefault(AGENT_ID, [])


def active_record(reg):
    """现役版本 = 该智能体最后一条 active/probation 记录"""
    for rec in reversed(records(reg)):
        if rec.get("status") in ACTIVE_STATUSES:
            return rec
    return None


def record_by_version(reg, version):
    for rec in reversed(records(reg)):
        if rec.get("version") == version:
            return rec
    return None


def source_path(rec):
    """某版本规格的不可变存档路径（registry 记录 → source_file/file 字段 → variants 按版本号兜底）"""
    for key in ("source_file", "file"):
        p = rec.get(key) or ""
        if key == "file":
            m = re.search(r"存档：([^）\s]+)", p)
            p = m.group(1) if m else ""
        if not p or p.startswith(".opencode/"):
            continue  # "file" 字段是现役文件路径，不是存档
        try:
            q = repo_path(p)
        except ValueError:
            continue
        if os.path.exists(q):
            return q
    hits = sorted(glob.glob(os.path.join(VARIANTS, f"{AGENT_ID}.v{rec.get('version')}.*.md")))
    return hits[-1] if hits else None


def append_record(reg, **fields):
    """只追加，不改历史记录。goal/metrics 默认沿用该智能体最近一条记录。"""
    recs = records(reg)
    last = recs[-1] if recs else {}
    rec = {"version": None, "parent": None, "status": None, "file": ".opencode/agents/" + AGENT_ID + ".md",
           "deployed_at": today(), "last_eval_at": None,
           "goal": last.get("goal"), "metrics": last.get("metrics"), "eval": None, "note": ""}
    rec.update(fields)
    recs.append(rec)
    return rec


# ---------- 台账指标（口径 = lib_meal.perf_compute，与 lib_glass 同构） ----------
def stats(rows):
    perf = L.perf_compute(list(rows), "")
    trading, entered = perf["trading_days"], perf["entered"]
    return {
        "trading_days": trading, "entered": entered, "wins": perf["wins"],
        "entry_rate": perf["entry_rate"], "win_rate": perf["win_rate"],
        "net_points": perf["net_points"],
        "avg_pnl": round(perf["net_points"] / entered, 2) if entered else 0.0,
        "north_star": round(perf["net_points"] / trading, 2) if trading else 0.0,
        "violation_count": perf["violation_count"], "consecutive_losses": perf["consecutive_losses"],
    }


def entered_pnls(rows):
    """已入场且盈亏为数字的行 → [(目标日, 盈亏)]，按目标日升序"""
    out = []
    for r in sorted(rows, key=row_date):
        c = r["cells"]
        p = L._f(c[L.C_PNL]) if c[L.C_STATUS] == "已入场" else None
        if p is not None:
            out.append((row_date(r), p))
    return out


def north_star_exact(st):
    return st["net_points"] / st["trading_days"] if st["trading_days"] else 0.0


def review_required(rows):
    """强制复盘观察窗（人读提示用，不是关口）：最近 10 笔入场胜率 < 0.70 即亮灯"""
    pnls = [p for _, p in entered_pnls(rows)]
    if len(pnls) < REVIEW_WIN:
        return False, ""
    wr = sum(1 for p in pnls[-REVIEW_WIN:] if p > 0) / REVIEW_WIN
    return (wr < REVIEW_RATE), f"最近{REVIEW_WIN}笔胜率 {wr:.3f}（<{REVIEW_RATE}）"


# ---------- 规格文件：冻结段与权限（与 gate_lib 同实现，权限范围换成 meal/） ----------
def split_frontmatter(text):
    t = text.replace("\r\n", "\n")
    if not t.startswith("---\n"):
        return None, t
    end = t.find("\n---\n", 4)
    if end < 0:
        return None, t
    return t[4:end], t[end + 5:]


def split_sections(body):
    out, title, buf = [], None, []
    for line in body.split("\n"):
        if line.startswith("## "):
            if title is not None:
                out.append((title, "\n".join(buf)))
            title, buf = line[3:].strip(), [line]
        elif title is not None:
            buf.append(line)
    if title is not None:
        out.append((title, "\n".join(buf)))
    return out


def frozen_blocks(text):
    fm, body = split_frontmatter(text)
    out = {}
    for title, sec in split_sections(body):
        for key in FROZEN_HEADINGS:
            if title.startswith(key):
                out[key] = sec
    return out


def frozen_changed(base, cand):
    fb, fc = frozen_blocks(base), frozen_blocks(cand)
    return [k for k in FROZEN_HEADINGS if fb.get(k) != fc.get(k)]


def section_changed(base, cand, heading):
    def block(text):
        secs = split_sections(split_frontmatter(text)[1])
        return next((sec for title, sec in secs if title.startswith(heading)), None)
    return block(base) != block(cand)


PARAM_RE = re.compile(r"\d\.\d+(?:[–\-]\d\.\d+)?×ATR5|\*\*ATR5\*\*\s*=")


def param_lines(text):
    from collections import Counter
    return Counter(ln.strip() for ln in split_frontmatter(text)[1].split("\n") if PARAM_RE.search(ln))


# 规格正文的两处版本自述（meal-researcher.md 与 glass 规格同款写法）
_SELF_VERSION_RES = (
    re.compile(r"(本提示词自述规格版本为\s*v)(\d+)"),
    re.compile(r"(本提示词自述版本（v)(\d+)"),
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def _without_comments(text):
    return _HTML_COMMENT_RE.sub("", text)


def self_version(text):
    body = _without_comments(text)
    for rx in _SELF_VERSION_RES:
        m = rx.search(body)
        if m:
            return int(m.group(2))
    return None


def stamp_self_version(text, version):
    out, pos = [], 0
    for m in _HTML_COMMENT_RE.finditer(text):
        out.append(_stamp_segment(text[pos:m.start()], version))
        out.append(m.group(0))
        pos = m.end()
    out.append(_stamp_segment(text[pos:], version))
    return "".join(out)


def _stamp_segment(seg, version):
    for rx in _SELF_VERSION_RES:
        seg = rx.sub(lambda m: m.group(1) + str(version), seg, count=1)
    return seg


def parse_permissions(fm):
    rules, cur, inside = [], None, False

    def unq(s):
        s = s.strip()
        return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'" else s

    for raw in fm.split("\n"):
        line = raw.split("#", 1)[0].rstrip()
        if re.match(r"^permissions:\s*$", line):
            inside = True
            continue
        if inside and re.match(r"^[^\s#][^:]*:", line):
            inside = False
        if not inside:
            continue
        m = re.match(r"^\s*-\s*action:\s*(.+?)\s*$", line)
        if m:
            cur = {"action": unq(m.group(1))}
            rules.append(cur)
            continue
        m = re.match(r"^\s+(action|resource|effect):\s*(.+?)\s*$", line)
        if m and cur is not None:
            cur[m.group(1)] = unq(m.group(2))
    return rules


def permission_guard(base_rules, cand_rules):
    """允许的权限改动：只许新增/收紧——新增放行必须落在 meal/ 范围，删除拒绝规则一律不行。
    返回违规说明（空 = 通过）"""
    problems = []
    key = lambda r: (r.get("action"), r.get("resource"), r.get("effect"))
    base_set = {key(r) for r in base_rules}
    cand_set = {key(r) for r in cand_rules}
    for r in cand_rules:
        if key(r) in base_set:
            continue
        if r.get("effect") == "allow" and not (str(r.get("resource", "")).startswith("meal/") or "meal/scripts/" in str(r.get("resource"))):
            problems.append(f"新增放行超出 meal/ 范围：{r.get('action')} {r.get('resource')}")
    for r in base_rules:
        if key(r) not in cand_set and r.get("effect") == "deny":
            problems.append(f"删除了拒绝规则：{r.get('action')} {r.get('resource')}")
    return problems


def frontmatter_head(fm):
    out, inside = [], False
    for raw in fm.split("\n"):
        if re.match(r"^permissions:\s*$", raw.split("#", 1)[0].rstrip()):
            inside = True
            continue
        if inside and re.match(r"^[^\s#][^:]*:", raw):
            inside = False
        if not inside:
            out.append(raw.rstrip())
    return "\n".join(out)


# ---------- 台账格式校验（judge 用：影子台账起算日之后的行） ----------
def parse_journal_lines(lines):
    return [{"idx": i, "cells": c, "line": ln}
            for i, ln in enumerate(lines)
            for c in [L.journal_cells(ln)]
            if re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", ln) and len(c) == 15]


def lint_journal_lines(lines):
    errs = []
    for i, line in enumerate(lines, 1):
        if not re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", line):
            continue
        c = L.journal_cells(line)
        if len(c) < 15:
            raw = [x.strip() for x in line.strip().strip("|").split("|")]
            errs.append({"line": i, "date": raw[0], "error": f"列数不足 15（实际 {len(raw)}）"})
            continue
        if c[L.C_VIOL] not in ("是", "否"):
            errs.append({"line": i, "date": c[0], "error": f"违规列应为 是/否，实际「{c[L.C_VIOL][:10]}」"})
        if c[L.C_DIR] not in DIRS:
            errs.append({"line": i, "date": c[0], "error": f"方向列异常「{c[L.C_DIR][:10]}」"})
        if c[L.C_STATUS] not in STATUSES:
            errs.append({"line": i, "date": c[0], "error": f"状态列异常「{c[L.C_STATUS][:10]}」"})
        if not re.fullmatch(r"v\d+", c[L.C_VER] or ""):
            errs.append({"line": i, "date": c[0], "error": f"规格版本列异常「{(c[L.C_VER] or '')[:10]}」"})
    return errs


# ---------- 影子状态 ----------
def load_state():
    return load_json(STATE_FILE, {"schema": "genesis.shadow-meal/1", "candidate": None, "history": []})


def save_state(st):
    write_text(STATE_FILE, json.dumps(st, ensure_ascii=False, indent=2) + "\n")


def shadow_journal_path():
    home = os.environ.get("MEAL_SHADOW_HOME", "")
    if home and os.path.exists(os.path.join(home, "meal", "journal.md")):
        return os.path.join(home, "meal", "journal.md")
    return os.path.join(SHADOW_DIR, "journal.md")  # 回退：仓库内的证据镜像（只读场景）


# ---------- 判定 ----------
def duty_verdict(vrows, act):
    """在岗关：现役版本违规即回滚；满 20 笔入场后，最近 20 笔合计亏损即回滚"""
    if act is None:
        return {"verdict": "alert", "reason": "registry 里没有现役版本", "version": None, "rollback_to": None}
    ver = "v%s" % act.get("version")
    st = stats(vrows)
    pnls = entered_pnls(vrows)
    last = [p for _, p in pnls[-DUTY_WINDOW:]]
    parent = act.get("parent")
    out = {"version": ver, "entries": len(pnls), "violations": st["violation_count"],
           "last_window_size": len(last), "last_window_sum": round(sum(last), 2),
           "verdict": "ok", "reason": "",
           "rollback_to": "v%s" % parent if parent is not None else None}
    if st["violation_count"] > 0:
        out.update(verdict="rollback", reason=f"现役 {ver} 出现违规 {st['violation_count']} 笔")
    elif len(pnls) >= DUTY_WINDOW and sum(last) < 0:
        out.update(verdict="rollback", reason=f"现役 {ver} 最近 {DUTY_WINDOW} 笔入场合计 {sum(last):+g} 点")
    return out


def shadow_verdict(main_rows, st, shadow_rows, shadow_format_errors=0):
    """影子关：候选 vs 现役。同一目标日区间、同一结算脚本、同一分母（口径与 glass 逐条一致）。"""
    cand = st.get("candidate")
    if not cand:
        return None
    since = norm_day(cand["since"])
    skips = {norm_day(s["date"]) for s in read_jsonl(SKIPS_FILE)}
    inc = [r for r in main_rows if row_date(r) >= since and row_date(r) not in skips]
    cr = [r for r in shadow_rows if row_date(r) >= since and row_date(r) not in skips]
    ist = stats(inc)
    days = ist["trading_days"]
    valid = {row_date(r) for r in inc if r["cells"][L.C_STATUS] != "数据缺失"}
    pnls = [p for d, p in entered_pnls(cr) if d in valid]
    net_c, entered_c = sum(pnls), len(pnls)
    ns_i = north_star_exact(ist)
    ns_c = net_c / days if days else 0.0
    er_i, er_c = (ist["entered"] / days if days else 0.0), (entered_c / days if days else 0.0)
    wr_i = ist["wins"] / ist["entered"] if ist["entered"] else 0.0
    wr_c = sum(1 for p in pnls if p > 0) / entered_c if entered_c else 0.0
    viol_c = sum(1 for r in cr if r["cells"][L.C_VIOL] == "是")
    sample_ok = entered_c >= MIN_ENTRIES and days >= MIN_DAYS
    diff = ns_c - ns_i
    # 差额门槛：相对现役北极星的 20%；现役为 0 时退化为「为正 / 为负」。EPS 吸收浮点误差
    eps = 1e-9
    if ns_i > 0:
        higher, lower = diff >= MARGIN * ns_i - eps, -diff >= MARGIN * ns_i - eps
    elif ns_i < 0:
        higher, lower = (ns_c > 0 and diff >= MARGIN * abs(ns_i) - eps), (ns_c <= ns_i and -diff >= MARGIN * abs(ns_i) - eps)
    else:
        higher, lower = ns_c > 0, ns_c < 0
    # 转正条件（2026-12-18 用户裁定：持续盈利是第一指标）：样本门槛 + 北极星差额达标 + 胜率不低于现役。
    # 入场率不是门槛：过滤型候选少出手、每笔更赚；北极星 = 入场率 × 每笔平均盈亏已内含该权衡。
    promote = (sample_ok and ns_c > ns_i and higher and wr_c >= wr_i)
    shadow_days = {row_date(r) for r in cr}
    streak = 0
    for r in sorted(inc, key=row_date, reverse=True):
        if row_date(r) in shadow_days:
            break
        streak += 1
    if viol_c > 0:
        verdict, reason = "eliminate", f"候选出现违规 {viol_c} 笔"
    elif shadow_format_errors:
        verdict, reason = "eliminate", f"影子台账有 {shadow_format_errors} 处格式错误"
    elif streak >= MISSING_STREAK:
        verdict, reason = "eliminate", f"连续 {streak} 个对照日没有产出研判行"
    elif days >= ZERO_ENTRY_DAYS and entered_c == 0 and ist["entered"] > 0 and valid <= shadow_days:
        verdict, reason = "eliminate", (f"对照满 {days} 个交易日候选仍零入场（现役同期入场 {ist['entered']} 笔），"
                                        "拿不到转正所需的样本，按无法取证淘汰")
    elif (days >= MIN_DAYS and entered_c < MIN_ENTRIES and entered_c * MAX_DAYS < MIN_ENTRIES * days
          and 2 * entered_c < ist["entered"] and valid <= shadow_days):
        verdict, reason = "eliminate", (f"对照满 {days} 个交易日候选入场仅 {entered_c} 笔（现役同期 {ist['entered']} 笔），"
                                        f"不到现役的一半；按此节奏到第 {MAX_DAYS} 个交易日也凑不够 {MIN_ENTRIES} 笔，"
                                        "拿不到转正所需的样本，按无法取证淘汰")
    elif promote:
        verdict = "promote"
        gap = diff / abs(ns_i) * 100 if ns_i else None
        reason = (f"北极星 {ns_c:.2f} 对 {ns_i:.2f}，高出 {gap:.0f}%" if gap is not None
                  else f"北极星 {ns_c:.2f} 对 {ns_i:.2f}") + "，胜率不低于现役"
        if er_c < er_i:
            reason += (f"（入场率 {er_c:.2f} 低于现役 {er_i:.2f}：入场率不作为转正门槛，"
                       "持续盈利是第一指标——用户裁定 2026-12-18）")
    elif days >= MAX_DAYS:
        verdict, reason = "eliminate", f"对照满 {days} 个交易日仍未转正"
    elif sample_ok and lower:
        verdict, reason = "eliminate", f"北极星 {ns_c:.2f} 对 {ns_i:.2f}，低 20% 以上"
    else:
        verdict = "observe"
        reason = (f"样本不足：候选入场 {entered_c}/{MIN_ENTRIES} 笔，对照 {days}/{MIN_DAYS} 个交易日"
                  if not sample_ok else "继续观察")
    return {"candidate": {"version": "v%s" % cand["version"], "since": cand["since"], "started_at": cand.get("started_at"),
                          "hypothesis": cand.get("hypothesis", ""), "file": cand.get("file")},
            "days": days, "sample_ok": sample_ok, "skipped_days": len(skips), "missing_streak": streak,
            "format_errors": shadow_format_errors,
            "candidate_stats": {"trading_days": days, "entered": entered_c, "wins": sum(1 for p in pnls if p > 0),
                                "entry_rate": round(er_c, 3), "win_rate": round(wr_c, 3), "net_points": round(net_c, 2),
                                "avg_pnl": round(net_c / entered_c, 2) if entered_c else 0.0,
                                "north_star": round(ns_c, 2), "violation_count": viol_c},
            "incumbent_stats": ist,
            "north_star": {"candidate": round(ns_c, 4), "incumbent": round(ns_i, 4), "diff": round(diff, 4)},
            "verdict": verdict, "reason": reason}


# ---------- 路径与文件 ----------
def shadow_home(need=True):
    """影子工作区（环境变量 MEAL_SHADOW_HOME 传入）；与主仓库互相包含即为非法"""
    raw = os.environ.get("MEAL_SHADOW_HOME", "")
    if not raw:
        if need:
            fail("未设置环境变量 MEAL_SHADOW_HOME（影子工作区路径由调度脚本传入）", 2)
        return None
    home = os.path.abspath(raw)
    if home == REPO or home.startswith(REPO + os.sep) or REPO.startswith(home + os.sep):
        fail("影子工作区不能与主仓库互相包含", 2)
    return home


def inside_repo(path, what):
    p = os.path.abspath(path)
    if not p.startswith(REPO + os.sep):
        fail(f"{what}必须位于仓库内：{path}", 2)
    if os.path.normpath(p) == os.path.normpath(ACTIVE_FILE):
        fail(f"{what}不能直接指向现役规格文件（改动请写成草稿）", 2)
    return p


def active_text():
    return read_text(ACTIVE_FILE) if os.path.exists(ACTIVE_FILE) else None


def active_rows(reg=None):
    """(registry, 现役记录, 主台账全部行, 主台账中规格版本=现役的行)"""
    reg = reg or load_registry()
    act = active_record(reg)
    rows = L.journal_parse(JOURNAL)
    ver = "v%s" % act["version"] if act else None
    return reg, act, rows, [r for r in rows if r["cells"][L.C_VER] == ver]


def max_version(reg):
    vs = [r.get("version") for r in records(reg) if isinstance(r.get("version"), int)]
    return max(vs) if vs else 0


def stamp_version(text, version):
    return stamp_self_version(text, version)


def archive_spec(src, version):
    """规格存为不可变存档（文件名含版本与时刻），返回仓库相对路径"""
    os.makedirs(VARIANTS, exist_ok=True)
    stem = f"{AGENT_ID}.v{version}.{dt.datetime.now():%Y%m%d-%H%M%S}"
    dst, n = os.path.join(VARIANTS, stem + ".md"), 2
    while os.path.exists(dst):
        dst = os.path.join(VARIANTS, f"{stem}-{n}.md")
        n += 1
    shutil.copyfile(src, dst)
    return rel_path(dst)


def install_spec(src):
    """把不可变存档逐字节装为现役规格文件"""
    os.makedirs(os.path.dirname(ACTIVE_FILE), exist_ok=True)
    shutil.copyfile(src, ACTIVE_FILE)


def archive_fields(src):
    return {"sha256": sha256_file(src), "source_file": rel_path(src)} if src else {}


def ensure_archive(rec):
    """退役登记前保证该版本有不可变存档：登记与 variants 里都没有时，以现役文件为准补存一份。
    必须在 install_spec 替换现役文件之前调用，否则存进存档的就成了新规格。"""
    arch = source_path(rec)
    if arch:
        return arch
    if os.path.exists(ACTIVE_FILE) and rec.get("version") is not None:
        return repo_path(archive_spec(ACTIVE_FILE, rec["version"]))
    return None


# ---------- 三道关的共同检查 ----------
def gate_problems(base, cand, kind):
    """候选规格相对现役的违规点（空列表 = 通过）。kind='shadow' 影子关（fix 关未移植，保留参数形状）"""
    if not cand or not cand.strip():
        return ["候选规格为空"]
    if base is None:
        return ["读不到现役规格文件"]
    probs = []
    changed = frozen_changed(base, cand)
    if changed:
        probs.append("冻结段被改动：" + "、".join(changed))
    bf, bb = split_frontmatter(base)
    cf, cb = split_frontmatter(cand)
    if cf is None or bb is None or cb is None:
        probs.append("候选规格的 frontmatter 不完整")
    else:
        if frontmatter_head(bf) != frontmatter_head(cf):
            probs.append("frontmatter 里 permissions 之外的字段被改动")
        probs += permission_guard(parse_permissions(bf), parse_permissions(cf))
    return probs


def diff_counts(base, cand):
    a = (split_frontmatter(base)[1] if base else "").split("\n")
    b = (split_frontmatter(cand)[1] or "").split("\n")
    add = dele = 0
    for ln in difflib.unified_diff(a, b, lineterm="", n=0):
        if ln.startswith("+++") or ln.startswith("---"):
            continue
        add += ln.startswith("+")
        dele += ln.startswith("-")
    return {"added_lines": add, "removed_lines": dele}


# ---------- 版本更替 ----------
def restore_parent(reg, act, reason, trigger, old_status, old_extra=None):
    """现役退场、父版本复任：追加两条登记，并把父版本存档装回现役文件。
    trigger：duty（在岗关）/ manual（人工）/ demote（退回影子）。返回 (事件, 失败原因)，至多一个非空。"""
    parent = act.get("parent")
    if parent is None:
        return None, f"现役 v{act['version']} 没有父版本，无处回退"
    prec = record_by_version(reg, parent)
    arch = source_path(prec) if prec else None
    if not arch:
        return None, f"父版本 v{parent} 没有不可变存档，无法复任"
    old = dict(version=act["version"], parent=parent, status=old_status, gate="rollback", trigger=trigger,
               deployed_at=act.get("deployed_at"), retired_at=today(), note=f"{GATE_LABEL[trigger]}：{reason}")
    old.update(archive_fields(ensure_archive(act)))
    old.update(old_extra or {})
    append_record(reg, **old)
    append_record(reg, version=parent, parent=prec.get("parent"), status="active", gate="rollback", trigger=trigger,
                  replaces=act["version"], note=f"{GATE_LABEL[trigger]}：{reason}", **archive_fields(arch))
    save_registry(reg)
    install_spec(arch)
    return {"type": "rollback", "from": "v%s" % act["version"], "to": "v%s" % parent, "reason": reason}, None


def finish_candidate(st, outcome, info):
    cand = st.get("candidate")
    st["candidate"] = None
    st.setdefault("history", []).append(dict(cand or {}, ended_at=now_iso(), outcome=outcome, result=info))


def candidate_event(kind, shadow):
    c, i = shadow["candidate_stats"], shadow["incumbent_stats"]
    ns = shadow["north_star"]
    if kind == "promote":
        return {"type": "promote", "version": shadow["candidate"]["version"],
                "text": f"{TAG}三道关：候选 {shadow['candidate']['version']} 转正，接替现役。"
                        f"北极星 {ns['candidate']:.2f} 对 {ns['incumbent']:.2f}，入场率 {c['entry_rate']:.2f} 对 {i['entry_rate']:.2f}，"
                        f"胜率 {c['win_rate']:.2f} 对 {i['win_rate']:.2f}，对照 {shadow['days']} 个交易日。"}
    return {"type": "eliminate", "version": shadow["candidate"]["version"],
            "text": f"{TAG}三道关：候选 {shadow['candidate']['version']} 淘汰——{shadow['reason']}。"
                    f"对照 {shadow['days']} 个交易日，候选入场 {c['entered']} 笔。"}


# ---------- 影子工作区 ----------
def sync_shadow(home, spec_src=None, snapshot=False):
    """同步影子工作区。规格 = 候选存档；脚本与参照物 = 主仓库副本；
    台账、指标、日报只在启用时取一次主仓库快照（此后影子自己记账）。"""
    os.makedirs(os.path.join(home, ".opencode", "agents"), exist_ok=True)
    if spec_src:
        shutil.copyfile(spec_src, os.path.join(home, SHADOW_SPEC))
    for rel in SYNC_ITEMS:
        s, d = os.path.join(REPO, rel), os.path.join(home, rel)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True, ignore=IGNORE)
        elif os.path.isfile(s):
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(s, d)
    if snapshot:
        os.makedirs(os.path.join(home, "meal", "daily"), exist_ok=True)
        for name in os.listdir(DAILY_DIR):
            if name.endswith(".md"):
                d = os.path.join(home, "meal", "daily", name)
                if not os.path.exists(d):
                    shutil.copy2(os.path.join(DAILY_DIR, name), d)
        for rel in ("meal/journal.md", "meal/performance.json"):
            s = os.path.join(REPO, rel)
            if os.path.exists(s):
                shutil.copy2(s, os.path.join(home, rel))


def main_target_day(rows):
    return max((row_date(r) for r in rows), default=None)


def default_since(rows):
    """对照起算日 = 主台账最大目标日的下一天（自然日）"""
    top = main_target_day(rows)
    return (dt.date.fromisoformat(top) + dt.timedelta(days=1)).isoformat() if top else today()


def iso_day(s):
    try:
        d = norm_day(s)
    except ValueError as e:
        fail("日期无法解析：%s" % e, 2)
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def dequeue(item):
    """队列里的这一项出队。jsonl 每次读取都是新对象，必须按内容匹配，不能用 is"""
    write_jsonl(QUEUE_FILE, [q for q in read_jsonl(QUEUE_FILE) if q != item])


# ---------- 子命令 ----------
def cmd_status(args):
    reg, act, rows, vrows = active_rows()
    o = stats(rows)
    duty = duty_verdict(vrows, act)
    st = load_state()
    cand = st.get("candidate")
    shadow = shadow_verdict(rows, st, L.journal_parse(shadow_journal_path())) if cand else None
    q = read_jsonl(QUEUE_FILE)
    rr, rt = review_required(rows)
    if args.json:
        emit({"ok": True, "active_version": "v%s" % act["version"] if act else None,
              "overall": o, "duty": duty, "shadow": shadow, "queue_length": len(q),
              "review_required": rr, "review_trigger": rt})
        return 0
    duty_note = duty["reason"] or f"现役 {duty['version']} 入场 {duty['entries']} 笔，违规 {duty['violations']} 笔"
    print(f"{TAG}现役版本：v{act['version'] if act else '?'}    北极星：{north_star_exact(o):.2f} 点/交易日"
          f"（净 {o['net_points']:+g} 点 ÷ {o['trading_days']} 个交易日）")
    print(f"达标线：胜率 {o['win_rate']:.3f}（≥{TARGET_WIN_RATE}）  入场率 {o['entry_rate']:.3f}（≥{TARGET_ENTRY_RATE}）"
          f"  违规 {o['violation_count']}（=0）")
    print(f"在岗关：{duty['verdict']}  {duty_note}")
    if shadow:
        cs, ns = shadow["candidate_stats"], shadow["north_star"]
        print(f"影子关：候选 {shadow['candidate']['version']}（起算 {shadow['candidate']['since']}）→ {shadow['verdict']}；{shadow['reason']}")
        print(f"        北极星 候选 {ns['candidate']:.2f} 对 现役 {ns['incumbent']:.2f}；"
              f"候选入场 {cs['entered']}/{MIN_ENTRIES} 笔，对照 {shadow['days']}/{MIN_DAYS} 个交易日")
    else:
        print("影子关：没有在测候选")
    review = f"是（{rt}）" if rr else "否"
    print(f"影子队列：{len(q)} 个候选    强制复盘：{review}")
    return 0


def cmd_verify(args):
    reg, act, _, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本")
    ver = "v%s" % act["version"]
    arch = source_path(act)
    if not arch:
        # 人工登记的基线可能只有 sha256_spec 锚点、没有存档：直接按锚点核对现役文件
        want = act.get("sha256_spec")
        if not want:
            fail("现役版本没有不可变存档，也没有 sha256_spec 锚点，无法核对", version=ver)
        cur = sha256_file(ACTIVE_FILE) if os.path.exists(ACTIVE_FILE) else None
        if cur == want:
            emit({"ok": True, "repaired": False, "version": ver, "sha256": want, "mode": "spec-anchor"})
            return 0
        if not args.repair:
            fail("现役规格文件与登记的 sha256_spec 不一致（无存档可恢复）", version=ver,
                 actual_sha256=cur)
        fail("现役规格文件与登记的 sha256_spec 不一致，且没有存档可恢复，须人工核对", version=ver,
             actual_sha256=cur)
    want = sha256_file(arch)
    out = {"version": ver, "archive": rel_path(arch), "archive_sha256": want}
    if act.get("sha256") and act["sha256"] != want:
        fail("不可变存档与登记的哈希不一致，存档被改动，未做恢复", **out)
    if act.get("sha256_spec") and act["sha256_spec"] != want:
        fail("登记的 sha256_spec 锚点与存档不一致，须人工核对（基线锚点是人工登记的）", **out)
    cur = sha256_file(ACTIVE_FILE) if os.path.exists(ACTIVE_FILE) else None
    if cur == want:
        emit(dict({"ok": True, "repaired": False, "version": ver, "sha256": want}))
        return 0
    out["actual_sha256"] = cur
    if not args.repair:
        fail("现役规格文件与登记存档不一致", **out)
    kept = None
    if cur is not None:  # 留证：被改动过的文件存一份，便于追查是谁改的
        kept = os.path.join(SHADOW_DIR, "divergent", f"{today()}-{dt.datetime.now():%H%M%S}.md")
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copyfile(ACTIVE_FILE, kept)
        kept = rel_path(kept)
    install_spec(arch)
    emit(dict({"ok": True, "repaired": True, "version": ver, "sha256": want, "kept": kept},
              **{"note": "现役规格文件与登记存档不一致，已恢复为登记版本"}))
    return 0


def cmd_rollback(args):
    reg, act, _, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本")
    reason = args.reason or "人工发起回滚"
    event, err = restore_parent(reg, act, reason, "manual", "retired")
    if err:
        fail(err, version="v%s" % act["version"])
    emit({"ok": True, "events": [event]})
    return 0


def cmd_demote(args):
    """现役版本退回影子对照（行为改动未经影子关即上线时的纠正动作），父版本复任"""
    home = shadow_home()
    st = load_state()
    if st.get("candidate"):
        fail(f"已有在测候选 v{st['candidate']['version']}，同时只测一个；先 shadow-drop")
    if not args.hypothesis.strip():
        fail("必须写明这个候选要检验的假设（--hypothesis）", 2)
    reg, act, rows, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本")
    arch_old = source_path(act)
    if not arch_old:  # 现役文件没有存档：以当前现役文件为准存一份
        arch_old = repo_path(archive_spec(ACTIVE_FILE, act["version"]))
    since = iso_day(args.since) if args.since else default_since(rows)
    cand = {"version": act["version"], "since": since, "started_at": now_iso(),
            "hypothesis": args.hypothesis.strip(), "file": rel_path(arch_old),
            "incumbent": "v%s" % act.get("parent"), "origin": "demote"}
    # 先建影子工作区（幂等、无副作用），再登记与改状态
    sync_shadow(home, arch_old, snapshot=True)
    event, err = restore_parent(reg, act, f"行为改动未经影子关即上线，退回影子对照（起算日 {since}）",
                                "demote", "shadow", {"since": since, "hypothesis": cand["hypothesis"]})
    if err:
        fail(err, version="v%s" % act["version"])
    st["candidate"] = cand
    save_state(st)
    emit({"ok": True, "candidate": cand, "events": [event]})
    return 0


def cmd_shadow_enqueue(args):
    src = inside_repo(args.file, "候选草稿")
    if not os.path.isfile(src):
        fail(f"候选草稿不存在：{args.file}", 2)
    if not args.hypothesis.strip():
        fail("必须写明可检验的改进想法（--hypothesis）", 2)
    text = read_text(src)
    probs = gate_problems(active_text(), text, "shadow")
    if probs:
        fail("候选不满足影子关的共同底线，未入队", problems=probs)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    st = load_state()
    if st.get("candidate") and st["candidate"].get("sha256") == digest:
        fail("同一份草稿已在影子对照中")
    queue = read_jsonl(QUEUE_FILE)
    if any(q.get("sha256") == digest for q in queue):
        fail("同一份草稿已在影子队列中")
    if len(queue) >= MAX_QUEUE:
        fail(f"影子队列已满（{len(queue)}/{MAX_QUEUE} 个未测候选），未入队："
             "先让队首测完，或用 shadow-drop 清掉不打算测的候选", 2)
    os.makedirs(os.path.join(SHADOW_DIR, "drafts"), exist_ok=True)
    dst = os.path.join(SHADOW_DIR, "drafts", f"{today()}-{digest[:8]}-{os.path.basename(src)}")
    shutil.copyfile(src, dst)  # 入队即定格：之后原草稿再改不影响队列
    append_jsonl(QUEUE_FILE, {"enqueued_at": now_iso(), "file": rel_path(dst), "sha256": digest,
                              "hypothesis": args.hypothesis.strip(), "from": rel_path(src)})
    emit({"ok": True, "queued": rel_path(dst), "queue_length": len(read_jsonl(QUEUE_FILE))})
    return 0


def cmd_shadow_start(args):
    st = load_state()
    if st.get("candidate"):
        emit({"ok": True, "started": False, "reason": f"已有在测候选 v{st['candidate']['version']}，同时只测一个"})
        return 0
    home = shadow_home()
    reg, act, rows, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本，无从对照")
    item, version, since = None, args.version, args.since
    if args.auto:
        queue = read_jsonl(QUEUE_FILE)
        if not queue:
            emit({"ok": True, "started": False, "reason": "影子队列为空"})
            return 0
        item = queue[0]
        src, hypothesis, since = repo_path(item["file"]), item["hypothesis"], item.get("since")
    else:
        if not args.file or not args.hypothesis:
            fail("需要 --auto，或同时给出 --file 与 --hypothesis", 2)
        src, hypothesis = inside_repo(args.file, "候选规格"), args.hypothesis
    cand_text = read_text(src)

    def rejected(why):
        """启用前被确定性规则拒绝：记入 history，队列里的这一项出队（否则会一直堵住后面的候选）"""
        st.setdefault("history", []).append({"file": rel_path(src), "outcome": "rejected_at_start",
                                             "at": now_iso(), "problems": why})
        save_state(st)
        if item is not None:
            dequeue(item)
        fail("候选未启用：" + "；".join(why), problems=why)

    probs = gate_problems(read_text(ACTIVE_FILE), cand_text, "shadow")
    if probs:
        rejected(["不满足影子关的共同底线——" + p for p in probs])
    if version == act["version"]:
        rejected([f"候选 v{version} 就是现役版本，无需对照"])
    since = iso_day(since) if since else default_since(rows)
    if not version:  # 版本号 = 登记簿最大版本号 + 1（不与在测候选撞号）；版本自述对齐后存为不可变存档
        version = max_version(reg) + 1
        stamped = stamp_version(cand_text, version) if self_version(cand_text) is not None else None
        if stamped is not None:
            tmp = os.path.join(SHADOW_DIR, "drafts", f"stamp-v{version}.md")
            write_text(tmp, stamped)
            src = repo_path(archive_spec(tmp, version))
            os.remove(tmp)
        else:
            src = repo_path(archive_spec(src, version))
    elif source_path(record_by_version(reg, version)):
        src = source_path(record_by_version(reg, version))  # 已有存档的版本号：一律用存档（如被退回影子的旧版本）
    else:
        src = repo_path(archive_spec(src, version))
    cand = {"version": version, "since": since, "started_at": now_iso(), "hypothesis": hypothesis.strip(),
            "file": rel_path(src), "sha256": sha256_file(src),
            "incumbent": "v%s" % act["version"], "origin": "queue" if args.auto else "manual"}
    sync_shadow(home, src, snapshot=True)
    append_record(reg, version=version, parent=act["version"], status="shadow", gate="shadow",
                  since=since, note=f"进入影子对照（起算日 {since}）：{cand['hypothesis']}", **archive_fields(src))
    save_registry(reg)
    if item is not None:
        dequeue(item)
    st["candidate"] = cand
    save_state(st)
    emit({"ok": True, "started": True, "candidate": cand})
    return 0


def cmd_shadow_prepare(args):
    st = load_state()
    cand = st.get("candidate")
    out = {"ok": True, "candidate": None, "runnable": False}
    if not cand:
        emit(dict(out, reason="没有在测候选"))
        return 0
    home = shadow_home()
    sync_shadow(home, repo_path(cand["file"]))  # 规格每夜恢复为候选存档：候选在影子里也不许改自己
    shadow_rows = L.journal_parse(os.path.join(home, "meal", "journal.md"))
    days = sorted({row_date(r) for r in L.journal_parse(JOURNAL)})
    target = days[-1] if days else None
    # settle_through：影子台账今晚结算到哪一天 = 主台账最新目标日的前一个目标日（该日行情已收盘可得）
    out.update(candidate="v%s" % cand["version"], since=cand["since"], target_day=target,
               settle_through=days[-2] if len(days) > 1 else None)
    if target is None or target < norm_day(cand["since"]):
        out["reason"] = "主台账最新目标日早于对照起算日，今晚影子无事可做"
    elif any(row_date(r) == target for r in shadow_rows):
        out["reason"] = "该目标日影子台账已有研判行"
    else:
        out["runnable"] = True
    emit(out)
    return 0


def cmd_shadow_skip(args):
    try:
        day = norm_day(args.date)
    except ValueError as e:
        fail("日期无法解析：%s" % e, 2)
    if not any(row_date(r) == day for r in L.journal_parse(JOURNAL)):
        fail(f"主台账没有目标日 {day} 的行，跳过记录必须对应一个真实的对照日")
    append_jsonl(SKIPS_FILE, {"date": day, "reason": args.reason, "at": now_iso()})
    emit({"ok": True, "skipped": day})
    return 0


def cmd_shadow_drop(args):
    st = load_state()
    cand = st.get("candidate")
    if not cand:
        fail("没有在测候选")
    if args.version is not None and args.version != "current" and args.version != str(cand["version"]):
        fail(f"在测候选是 v{cand['version']}，不是 v{args.version}")
    reg = load_registry()
    src = repo_path(cand["file"])
    append_record(reg, version=cand["version"], parent=int(cand["incumbent"][1:]) if cand.get("incumbent") else None,
                  status="retired", gate="shadow", note=f"影子对照中途放弃：{args.reason}",
                  **archive_fields(src if os.path.exists(src) else None))
    save_registry(reg)
    finish_candidate(st, "dropped", {"reason": args.reason})
    save_state(st)
    emit({"ok": True, "dropped": "v%s" % cand["version"]})
    return 0


def cmd_judge(args):
    """在岗关（现役违规、或满 20 笔后最近 20 笔合计亏损 → 回滚）+ 影子关（转正 / 淘汰 / 继续观察）"""
    reg, act, rows, vrows = active_rows()
    st = load_state()
    home, cand = shadow_home(need=False), st.get("candidate")
    shadow_rows, fmt_errs = [], 0
    if cand and home:  # 镜像影子台账进证据目录（随当晚归档提交）
        jp = os.path.join(home, "meal", "journal.md")
        if os.path.exists(jp):
            lines = read_text(jp).replace("\r\n", "\n").split("\n")
            since = norm_day(cand["since"])
            fmt_errs = sum(1 for e in lint_journal_lines(lines) if norm_day(e["date"]) >= since)
            shadow_rows = L.journal_parse(jp)
            os.makedirs(SHADOW_DIR, exist_ok=True)
            shutil.copy2(jp, os.path.join(SHADOW_DIR, "journal.md"))
            pp = os.path.join(home, "meal", "performance.json")
            if os.path.exists(pp):
                shutil.copy2(pp, os.path.join(SHADOW_DIR, "performance.json"))
    else:
        shadow_rows = L.journal_parse(shadow_journal_path())
    events = []
    duty = duty_verdict(vrows, act)
    if duty["verdict"] == "rollback":
        event, err = restore_parent(reg, act, duty["reason"], "duty", "retired")
        if err:
            duty.update(verdict="alert", reason=f"{duty['reason']}；但{err}")
            events.append({"type": "alert", "text": f"{TAG}三道关：{duty['reason']}，但无法回滚——{err}。"})
        else:
            events.append({"type": "rollback", "text": f"{TAG}三道关：现役 {event['from']} 已自动回滚到 {event['to']}——{event['reason']}。"})
    elif duty["verdict"] == "alert":
        events.append({"type": "alert", "text": f"{TAG}三道关：{duty['reason']}。"})
    shadow = shadow_verdict(rows, st, shadow_rows, fmt_errs)
    if shadow:
        if shadow["candidate"]["version"] == duty.get("version") and duty["verdict"] != "rollback":
            shadow.update(verdict="eliminate", reason="候选已是现役版本，无需对照")
        if shadow["verdict"] == "promote":
            src = repo_path(shadow["candidate"]["file"])
            old = active_record(reg)
            if old:
                append_record(reg, version=old["version"], parent=old.get("parent"), status="retired", gate="shadow",
                              deployed_at=old.get("deployed_at"), retired_at=today(),
                              note=f"被 v{shadow['candidate']['version']} 转正替代", **archive_fields(ensure_archive(old)))
            append_record(reg, version=st["candidate"]["version"], parent=old["version"] if old else None, status="active",
                          gate="shadow", note=f"影子关转正（对照 {shadow['days']} 个交易日）：{shadow['reason']}。"
                                              f"假设：{st['candidate'].get('hypothesis', '')}", **archive_fields(src))
            save_registry(reg)
            install_spec(src)
            finish_candidate(st, "promoted", shadow)
            events.append(candidate_event("promote", shadow))
        elif shadow["verdict"] == "eliminate":
            c = st["candidate"]
            append_record(reg, version=c["version"], status="retired", gate="shadow",
                          parent=int(c["incumbent"][1:]) if c.get("incumbent") else None,
                          note=f"影子关淘汰（对照 {shadow['days']} 个交易日）：{shadow['reason']}",
                          **archive_fields(repo_path(c["file"]) if os.path.exists(repo_path(c["file"])) else None))
            save_registry(reg)
            finish_candidate(st, "eliminated", shadow)
            events.append(candidate_event("eliminate", shadow))
        save_state(st)
    append_jsonl(VERDICTS_FILE, {"at": now_iso(), "duty": duty, "shadow": shadow,
                                  "events": [{k: v for k, v in e.items() if k != "text"} for e in events]})
    emit({"ok": True, "duty": duty, "shadow": shadow, "events": events})
    return 0


def cmd_diff(args):
    cand_path = inside_repo(args.candidate, "候选规格")
    base, cand = active_text(), read_text(cand_path)
    bf, _ = split_frontmatter(base or "")
    cf, _ = split_frontmatter(cand or "")
    probs = gate_problems(base, cand, "shadow")
    emit({"ok": True, "base_version": self_version(base or ""), "candidate": rel_path(cand_path),
          "candidate_version": self_version(cand), "frozen_changed": frozen_changed(base or "", cand or ""),
          "frontmatter_head_changed": (bf is None or cf is None or frontmatter_head(bf) != frontmatter_head(cf)),
          "permission_problems": permission_guard(parse_permissions(bf or ""), parse_permissions(cf or "")),
          "diff": diff_counts(base, cand),
          "shadow_gate": {"ok": not probs, "problems": probs}})
    return 0


def cmd_lint(args):
    """结构校验转调 meal/scripts/lint_meal.py（口径唯一，不在本脚本里另写一套）"""
    r = subprocess.run([sys.executable, os.path.join(REPO, "meal", "scripts", "lint_meal.py"), "--json"],
                       capture_output=True, text=True, timeout=180)
    try:
        obj = json.loads(r.stdout) if r.stdout.strip() else None
    except Exception:
        obj = None
    if not isinstance(obj, dict):
        obj = {"ok": False, "errors": [(r.stderr or r.stdout or "lint_meal.py 无输出")[-300:]]}
    emit(obj)
    return 0 if r.returncode == 0 and obj.get("ok") else 1


def cmd_fingerprint(args):
    """主仓库内容指纹：逐文件哈希后汇总。--save 存明细，--compare 与存的明细比对给出改动清单。

    覆盖范围刻意只有豆粕领地（meal/、豆粕规格那一个文件、registry、豆粕影子证据、两份根文档）
    而不含 glass/ 与其他智能体的规格（.opencode/agents/ 只取本品种那一个文件）：
    影子会话的越权监测以本品种为界；玻璃链自己的活动由玻璃侧的 deploy.py fingerprint 管，
    两条线并发（用户 2026-12-16 裁定「撞上，并发就好了」）时不互相误报。"""
    digests = {}
    for rel in ("meal", ".opencode/agents/meal-researcher.md", "genesis/registry.json",
                "genesis/shadow-meal", "README.md", "agent-self-evolution.md"):
        p = os.path.join(REPO, rel)
        files = [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs]
        for f in files:
            # __pycache__ 是运行缓存；meal/data-cache 是已被 git 忽略的行情缓存（主仓库自己的脚本会写它）。
            # 二者都不会进归档，不参与「影子会话有没有改动主仓库」的比对。
            if "__pycache__" in f or f.endswith(".pyc") or os.sep + "data-cache" + os.sep in f:
                continue
            with open(f, "rb") as fh:
                digests[rel_path(f)] = hashlib.sha256(fh.read()).hexdigest()
    out = {"ok": True, "files": len(digests),
           "digest": hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest()[:16]}
    if args.save:
        write_text(args.save, json.dumps(digests))
    if args.compare:
        old = load_json(args.compare, {})
        out.update(changed=sorted(k for k in digests if k in old and old[k] != digests[k]),
                   added=sorted(k for k in digests if k not in old),
                   removed=sorted(k for k in old if k not in digests))
        out["ok"] = not (out["changed"] or out["added"] or out["removed"])
    emit(out)
    return 0 if out["ok"] else 1


def main():
    ap = argparse.ArgumentParser(description="豆粕三道关的执行入口（另写、additive，不碰 glass 判定链）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("status")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_status)
    sub.add_parser("judge").set_defaults(fn=cmd_judge)
    p = sub.add_parser("verify")
    p.add_argument("--repair", action="store_true")
    p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("rollback")
    p.add_argument("--reason", default="")
    p.set_defaults(fn=cmd_rollback)
    p = sub.add_parser("demote")
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--since", default=None)
    p.set_defaults(fn=cmd_demote)
    p = sub.add_parser("shadow-enqueue")
    p.add_argument("--file", required=True)
    p.add_argument("--hypothesis", required=True)
    p.set_defaults(fn=cmd_shadow_enqueue)
    p = sub.add_parser("shadow-start")
    p.add_argument("--auto", action="store_true")
    p.add_argument("--file")
    p.add_argument("--hypothesis", default="")
    p.add_argument("--version", type=int)
    p.add_argument("--since")
    p.set_defaults(fn=cmd_shadow_start)
    sub.add_parser("shadow-prepare").set_defaults(fn=cmd_shadow_prepare)
    p = sub.add_parser("shadow-skip")
    p.add_argument("--date", required=True)
    p.add_argument("--reason", default="")
    p.set_defaults(fn=cmd_shadow_skip)
    p = sub.add_parser("shadow-drop")
    p.add_argument("version", nargs="?", default="current")
    p.add_argument("--reason", default="人工放弃")
    p.set_defaults(fn=cmd_shadow_drop)
    p = sub.add_parser("diff")
    p.add_argument("--candidate", required=True)
    p.set_defaults(fn=cmd_diff)
    sub.add_parser("lint").set_defaults(fn=cmd_lint)
    p = sub.add_parser("fingerprint")
    p.add_argument("--save")
    p.add_argument("--compare")
    p.set_defaults(fn=cmd_fingerprint)
    args = ap.parse_args()
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
