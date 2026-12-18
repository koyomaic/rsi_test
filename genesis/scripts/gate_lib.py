#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gate_lib.py — 创世三道关共用库（北极星计算、关卡判定、冻结段比对、登记簿读写）

被 genesis/scripts/north_star.py（只读）与 genesis/scripts/deploy.py（执行）共用。
指标口径直接复用 glass/scripts/lib_glass.py 的解析与重算函数，不另起一套算法：
北极星 = net_points / trading_days，与 performance.json 同源。

路径约定：仓库根由本文件位置推出；影子工作区路径只从环境变量 GENESIS_SHADOW_HOME
读取（公开仓不写死本机路径）。"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(REPO, "glass", "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "glass", "scripts"))
import lib_glass as L  # noqa: E402

AGENT_ID = "glass-researcher"
ACTIVE_FILE = os.path.join(REPO, ".opencode", "agents", AGENT_ID + ".md")
REGISTRY = os.path.join(REPO, "genesis", "registry.json")
VARIANTS = os.path.join(REPO, "genesis", "variants")
# 关卡证据目录（状态、队列、判定、跳过记录、影子台账镜像）。
# 环境变量 GENESIS_GATE_STATE_DIR 只供演练把证据改落到别处，正式运行不设。
SHADOW_DIR = os.environ.get("GENESIS_GATE_STATE_DIR") or os.path.join(REPO, "genesis", "shadow")
if os.path.abspath(SHADOW_DIR) == REPO or os.path.abspath(SHADOW_DIR).startswith(REPO + os.sep) \
        and not os.path.abspath(SHADOW_DIR).startswith(os.path.join(REPO, "genesis") + os.sep):
    raise SystemExit("关卡证据目录须位于仓库 genesis/ 之下，或仓库之外的演练目录")
STATE_FILE = os.path.join(SHADOW_DIR, "state.json")
QUEUE_FILE = os.path.join(SHADOW_DIR, "queue.jsonl")
VERDICTS_FILE = os.path.join(SHADOW_DIR, "verdicts.jsonl")
SKIPS_FILE = os.path.join(SHADOW_DIR, "skips.jsonl")
FIX_DIR = os.path.join(REPO, "genesis", "fix")
JOURNAL = os.path.join(REPO, "glass", "journal.md")
PERF = os.path.join(REPO, "glass", "performance.json")
DAILY_DIR = os.path.join(REPO, "glass", "daily")
SHADOW_HOME = os.environ.get("GENESIS_SHADOW_HOME", "")

# 判定阈值（默认值；用户 2026-12-10 批准方案时未改；ZERO_ENTRY_DAYS / MAX_QUEUE 为 2026-12-16 用户批准新增）
MIN_ENTRIES = 20        # 影子候选：最少入场笔数
MIN_DAYS = 30           # 影子对照：最少交易日
MAX_DAYS = 60           # 影子对照：满 60 个交易日仍未转正即淘汰
MARGIN = 0.20           # 北极星差额门槛（相对现役）
DUTY_WINDOW = 20        # 在岗关：最近 20 笔入场合计亏损即回滚
TARGET_WIN_RATE = 0.85  # 达标线（保留）
TARGET_ENTRY_RATE = 0.80
ACTIVE_STATUSES = ("active", "probation")

PARAMS_HEADING = "五、策略参数基线"  # L1 参数：只能走影子关，修复关不得改
MISSING_STREAK = 3       # 影子候选：连续 3 个对照日没出研判行 → 按不可靠淘汰
ZERO_ENTRY_DAYS = 10     # 影子候选：对照满 10 日仍零入场、而现役同期有入场 → 拿不到转正样本，按无法取证淘汰
MAX_QUEUE = 3            # 影子队列：最多排 3 个未测候选，满员时不再收新草稿
FAULT_FRESH_DAYS = 7     # 修复关只认最近 7 天内的故障记录（旧故障不能当改行为的借口）
FAULT_AHEAD_DAYS = 7     # 台账行按目标日命名，可比写入当晚晚几天（周五晚写周一的行）：允许日期比今天晚这么多天

FROZEN_HEADINGS = ("三、结算规则", "六、硬边界")  # L0：任何一道关都不得改
FAULT_TYPES = ("permission_denied", "data_missing", "format_error", "violation")
FAULT_NAMES = {"permission_denied": "权限被拒", "data_missing": "数据缺失",
               "format_error": "格式错误", "violation": "违规"}
DIRS = ("多", "空", "观望", "中性")
STATUSES = ("待结算", "已入场", "未触发", "观望", "数据缺失")
REPORT_HEADINGS = ("## 数据快照", "## 昨日信号结算", "## 当日复盘", "## 明日研判", "## 风险提示")


# ---------- 基础 ----------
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
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(item, ensure_ascii=False) + "\n")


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


def records(reg, agent_id=AGENT_ID):
    return reg.setdefault("agents", {}).setdefault(agent_id, [])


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
    """某版本规格的不可变存档路径（registry 记录 → file 字段 → variants 按版本号兜底）"""
    for key in ("source_file", "file"):
        p = rec.get(key) or ""
        if key == "file":
            m = re.search(r"存档：([^）\s]+)", p)
            p = m.group(1) if m else ""
        if p and os.path.exists(repo_path(p)) and not p.startswith(".opencode/"):
            return repo_path(p)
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


# ---------- 台账指标 ----------
def stats(rows):
    """一组台账行的指标（口径 = lib_glass.perf_compute）。北极星 = 净盈亏 ÷ 交易日。"""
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


# ---------- 校验器 ----------
def parse_journal_lines(lines):
    """台账行 → [{idx, cells, line}]。解析规则只有一处：lib_glass.journal_cells
    （前 14 列按竖线切分，第 15 列备注整段保留——备注里的竖线是历史惯例，不算分隔符）"""
    return [{"idx": i, "cells": c, "line": ln}
            for i, ln in enumerate(lines)
            for c in [L.journal_cells(ln)]
            if re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", ln) and len(c) == 15]


def lint_journal_lines(lines):
    """台账格式校验：只看前 15 列的形状（备注列内出现竖线属历史惯例，不算错）"""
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


def lint_artifacts(journal_lines, perf_obj, report_text):
    """台账 + 指标文件 + 最新日报 三项格式校验，返回错误列表（空 = 通过）"""
    errs = lint_journal_lines(journal_lines)
    parsed = parse_journal_lines(journal_lines)
    if isinstance(perf_obj, dict):
        st = stats(parsed)
        for key in ("trading_days", "entered", "wins", "net_points", "violation_count"):
            if key in perf_obj and perf_obj.get(key) != st[key]:
                errs.append({"file": "performance.json", "error": f"{key}={perf_obj.get(key)} 与台账重算值 {st[key]} 不一致"})
    else:
        errs.append({"file": "performance.json", "error": "不是合法的指标对象"})
    if report_text is None:
        errs.append({"file": "daily", "error": "日报目录为空"})
    else:
        miss = [h for h in REPORT_HEADINGS if h not in report_text]
        if miss:
            errs.append({"file": "daily", "error": "日报缺少固定节：" + "、".join(miss)})
    return errs


def committed_head(rel):
    """取已提交进 git 的版本（git show HEAD:<rel>）；取不到返回 None"""
    try:
        r = subprocess.run(["git", "-C", REPO, "show", f"HEAD:{rel}"], capture_output=True, timeout=20)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
    except Exception:
        return None


def latest_report_text(lines=None):
    files = sorted(glob.glob(os.path.join(DAILY_DIR, "*.md")))
    return read_text(files[-1]) if files else None


# ---------- 规格文件：冻结段与权限 ----------
def split_frontmatter(text):
    """'---\\n…\\n---\\n' → (frontmatter 文本, 正文)；没有 frontmatter 返回 (None, 全文)"""
    t = text.replace("\r\n", "\n")
    if not t.startswith("---\n"):
        return None, t
    end = t.find("\n---\n", 4)
    if end < 0:
        return None, t
    return t[4:end], t[end + 5:]


def split_sections(body):
    """正文按行首二级标题切分 → [(标题, 该段全文含标题行)]"""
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
    """返回被改动的冻结段名单（空列表 = 逐字一致；缺段也算被改动）"""
    fb, fc = frozen_blocks(base), frozen_blocks(cand)
    return [k for k in FROZEN_HEADINGS if fb.get(k) != fc.get(k)]


def section_changed(base, cand, heading):
    """某个二级标题下的整段是否逐字一致（缺段也算被改动）"""
    def block(text):
        secs = split_sections(split_frontmatter(text)[1])
        return next((sec for title, sec in secs if title.startswith(heading)), None)
    return block(base) != block(cand)


PARAM_RE = re.compile(r"\d\.\d+(?:[–\-]\d\.\d+)?×ATR5|\*\*ATR5\*\*\s*=")  # 参数基线行的识别式


def param_lines(text):
    """规格正文里写明参数基线数值的行（多重集）；修复关要求它们在候选里逐字保留"""
    from collections import Counter
    return Counter(ln.strip() for ln in split_frontmatter(text)[1].split("\n") if PARAM_RE.search(ln))


# 规格正文的两处版本自述：开头段「本提示词自述规格版本为 vN」、2.1「本提示词自述版本（vN）」。
# 文末 <!-- --> 更新日志里引用的旧句（「…v7」→「v8」）是历史记录，不属于自述。
_SELF_VERSION_RES = (
    re.compile(r"(本提示词自述规格版本为\s*v)(\d+)"),
    re.compile(r"(本提示词自述版本（v)(\d+)"),
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def _without_comments(text):
    """去掉 HTML 注释块后的正文（文末更新日志写在注释里）"""
    return _HTML_COMMENT_RE.sub("", text)


def self_version(text):
    """规格正文里自述的版本号（没有 → None）"""
    body = _without_comments(text)
    for rx in _SELF_VERSION_RES:
        m = rx.search(body)
        if m:
            return int(m.group(2))
    return None


def stamp_self_version(text, version):
    """把规格正文两处版本自述改成指定版本号：每种写法只改注释之外的第一处，只动自述里的数字"""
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
    """frontmatter 文本 → 规则列表 [{action, resource, effect}]（不依赖 yaml 库；注释忽略）"""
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
    """修复关允许的权限改动：只许新增/收紧——新增放行必须落在 glass/ 范围，删除拒绝规则一律不行。
    返回违规说明（空 = 通过）"""
    problems = []
    key = lambda r: (r.get("action"), r.get("resource"), r.get("effect"))
    base_set = {key(r) for r in base_rules}
    cand_set = {key(r) for r in cand_rules}
    for r in cand_rules:
        if key(r) in base_set:
            continue
        if r.get("effect") == "allow" and not (str(r.get("resource", "")).startswith("glass/") or "glass/scripts/" in str(r.get("resource"))):
            problems.append(f"新增放行超出 glass/ 范围：{r.get('action')} {r.get('resource')}")
    for r in base_rules:
        if key(r) not in cand_set and r.get("effect") == "deny":
            problems.append(f"删除了拒绝规则：{r.get('action')} {r.get('resource')}")
    return problems


def frontmatter_head(fm):
    """frontmatter 里 permissions 之外的顶层行（description/mode/steps 等），逐字保留用"""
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


def version_of_file(path):
    m = re.search(r"\.v(\d+)(?:[.\-]|$)", os.path.basename(path))
    return int(m.group(1)) if m else None


# ---------- 故障记录核实（修复关用，全部确定性）----------
def evidence_permission_denied(day, agent_id=AGENT_ID):
    """当日该智能体在主仓库目录下的会话里被权限拒绝的工具调用（只读查询 opencode 会话库）。

    日期按「被拒那一刻」归属（部件时间戳），不按会话创建时间——晚上起的会话标题写的是次日目标日。
    影子工作区、临时测试目录的会话不算——修复关只认现役版本的故障记录。"""
    db = os.environ.get("OPENCODE_DB") or os.path.join(os.path.expanduser("~"), ".local", "share", "opencode", "opencode.db")
    if not os.path.exists(db):
        return {"verified": False, "count": 0, "reason": "会话库不可读"}
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        start = int(dt.datetime.strptime(day, "%Y-%m-%d").timestamp() * 1000)
        repo_dir = os.path.realpath(REPO)
        sids = [r[0] for r in con.execute("select id, directory from session_v2 where agent=?", (agent_id,))
                if r[1] and os.path.realpath(r[1]) == repo_dir]
        if not sids:
            con.close()
            return {"verified": False, "count": 0, "reason": "主仓库目录下没有该智能体的会话"}
        marks = ",".join("?" * len(sids))
        hits = []
        for sid, when, data in con.execute(
                "select session_id, time_created, data from session_part where type='tool' "
                f"and data like '%permission.rejected%' and session_id in ({marks})", sids):
            if not when or not (start <= when < start + 86400000):
                continue
            try:
                st = json.loads(data).get("state") or {}
            except Exception:
                continue
            err = st.get("error") or {}
            if st.get("status") == "error" and err.get("type") == "permission.rejected":
                inp = st.get("input") or {}
                hits.append({"session": sid, "time": dt.datetime.fromtimestamp(when / 1000).strftime("%H:%M"),
                             "tool": (inp.get("command") or inp.get("path") or "")[:120]})
        con.close()
    except Exception as e:  # 会话库打不开不算核实通过
        return {"verified": False, "count": 0, "reason": f"会话库查询失败：{type(e).__name__}"}
    return {"verified": bool(hits), "count": len(hits), "hits": hits[:5],
            **({} if hits else {"reason": "当日主仓库目录下该智能体没有被拒绝的工具调用"})}


def evidence_data_missing(rows):
    hit = [row_date(r) for r in rows if r["cells"][L.C_STATUS] == "数据缺失"]
    return {"verified": bool(hit), "dates": hit}


def evidence_violation(rows):
    hit = [row_date(r) for r in rows if r["cells"][L.C_VIOL] == "是"]
    return {"verified": bool(hit), "dates": hit}


def committed_list(dir_rel):
    """已提交进 git 的某目录下文件名列表；取不到返回 []"""
    try:
        r = subprocess.run(["git", "-C", REPO, "ls-tree", "--name-only", f"HEAD:{dir_rel}"], capture_output=True, timeout=20)
        return r.stdout.decode("utf-8", "replace").split("\n") if r.returncode == 0 else []
    except Exception:
        return []


def evidence_format_error(day=None):
    """格式错误的故障记录只认已提交进 git 的版本（防止先制造错误再引用）。

    day=None：列出全部错误；给定日期：只看该目标日的台账行、as_of 等于该日的指标文件、该日的日报。"""
    text = committed_head("glass/journal.md") or read_text(JOURNAL)
    lines = text.replace("\r\n", "\n").split("\n")
    perf_text = committed_head("glass/performance.json")
    try:
        perf_obj = json.loads(perf_text) if perf_text else load_json(PERF, None)
    except Exception:
        perf_obj = None
    if day is None:
        report = None
        for name in sorted(committed_list("glass/daily")):
            if name.strip().endswith(".md"):
                report = committed_head(f"glass/daily/{name.strip().strip('/')}")
        errs = lint_artifacts(lines, perf_obj, report)
        return {"verified": bool(errs), "errors": errs[:10], "error_count": len(errs)}
    ymd = norm_day(day)
    errs = [e for e in lint_journal_lines(lines) if norm_day(e.get("date", "")) == ymd]
    parsed = parse_journal_lines(lines)
    if isinstance(perf_obj, dict) and perf_obj.get("as_of") == day and parsed:
        st = stats(parsed)
        for key in ("trading_days", "entered", "wins", "net_points", "violation_count"):
            if key in perf_obj and perf_obj.get(key) != st[key]:
                errs.append({"file": "performance.json", "error": f"{key}={perf_obj.get(key)} 与台账重算值 {st[key]} 不一致"})
    report = committed_head(f"glass/daily/{ymd}.md")
    if report:
        miss = [h for h in REPORT_HEADINGS if h not in report]
        if miss:
            errs.append({"file": f"daily/{ymd}.md", "error": "日报缺少固定节：" + "、".join(miss)})
    return {"verified": bool(errs), "errors": errs[:10], "error_count": len(errs)}


def working_lint():
    """工作区现状的格式校验（台账行 / 指标文件与台账是否对得上 / 最新日报固定节）"""
    lines = read_text(JOURNAL).replace("\r\n", "\n").split("\n")
    return lint_artifacts(lines, load_json(PERF, None), latest_report_text())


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


def load_state():
    return load_json(STATE_FILE, {"schema": "genesis.shadow/1", "candidate": None, "history": []})


def save_state(st):
    write_text(STATE_FILE, json.dumps(st, ensure_ascii=False, indent=2) + "\n")


def shadow_journal_path():
    if SHADOW_HOME and os.path.exists(os.path.join(SHADOW_HOME, "glass", "journal.md")):
        return os.path.join(SHADOW_HOME, "glass", "journal.md")
    return os.path.join(SHADOW_DIR, "journal.md")  # 回退：仓库内的证据镜像（只读场景）


def shadow_verdict(main_rows, st, shadow_rows, shadow_format_errors=0):
    """影子关：候选 vs 现役。同一目标日区间、同一结算脚本、同一分母。

    分母 = 现役在对照窗口内的交易日数（状态≠数据缺失的行）。候选在这些日子里：
    有入场行按实际盈亏计入；没有行或数据缺失按 0 计——候选漏跑一天不能白得一天。
    被调度器跳过的目标日（skips.jsonl）两侧一并剔除。
    候选不可靠即淘汰：出现违规、影子台账有格式错误、连续多个对照日没有研判行。
    """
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
    # 差额门槛：相对现役北极星的 20%；现役为 0 时退化为「为正 / 为负」。EPS 吸收浮点误差（恰好 20% 算达到）
    eps = 1e-9
    if ns_i > 0:
        higher, lower = diff >= MARGIN * ns_i - eps, -diff >= MARGIN * ns_i - eps
    elif ns_i < 0:
        higher, lower = (ns_c > 0 and diff >= MARGIN * abs(ns_i) - eps), (ns_c <= ns_i and -diff >= MARGIN * abs(ns_i) - eps)
    else:
        higher, lower = ns_c > 0, ns_c < 0
    # 转正条件（用户裁定 2026-12-18：持续盈利是第一指标，盈利够就可以转）：
    # 样本门槛 + 北极星高于现役且差额达标 + 胜率不低于现役。
    # 入场率不再是门槛：过滤型候选少出手、每笔更赚，入场率天然低于现役，旧条件（er_c >= er_i）让它们永远无法转正。
    # 北极星 = 入场率 × 每笔入场平均盈亏，所以入场率更低而北极星高出 20% 的候选，每笔入场平均盈亏必然更高。
    promote = (sample_ok and ns_c > ns_i and higher and wr_c >= wr_i)
    # 连续多少个对照日（自主台账末行往前数）候选没有研判行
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
        # 过滤型候选的常见死法：按自己的假设把信号全过滤掉 → 永远攒不够 MIN_ENTRIES 笔入场，
        # 既转不了正、也不会被判「低 20%」（那一条要求样本够），只能白占影子位等到 MAX_DAYS。
        # 条件刻意收紧：现役同期必须有过入场（大盘都不出手的日子不算候选的错），
        # 且候选每个对照日都出了研判行（缺行由上面 MISSING_STREAK 那条管）。
        verdict, reason = "eliminate", (f"对照满 {days} 个交易日候选仍零入场（现役同期入场 {ist['entered']} 笔），"
                                        "拿不到转正所需的样本，按无法取证淘汰")
    elif (days >= MIN_DAYS and entered_c < MIN_ENTRIES and entered_c * MAX_DAYS < MIN_ENTRIES * days
          and 2 * entered_c < ist["entered"] and valid <= shadow_days):
        # 同一个死法的轻症（2026-12-18：用户裁定「入场率不作为转正门槛」，并裁定其余事项按助手建议执行；本条是配套）。
        # 入场率不再是门槛之后，低入场率候选唯一的拦路石是样本——满 MAX_DAYS 日仍凑不够 MIN_ENTRIES 笔，
        # 就只能白占影子位到期。对照过半（MIN_DAYS 日）时按当前节奏推算：到期凑不够样本，且比现役慢一半以上
        # （现役也慢的清淡行情不算候选的错）→ 同样按无法取证淘汰，不必等到第 MAX_DAYS 日。
        # 全部用整数比较：恰好踩线（30 日 10 笔、恰好现役的一半）不算。
        verdict, reason = "eliminate", (f"对照满 {days} 个交易日候选入场仅 {entered_c} 笔（现役同期 {ist['entered']} 笔），"
                                        f"不到现役的一半；按此节奏到第 {MAX_DAYS} 个交易日也凑不够 {MIN_ENTRIES} 笔，"
                                        "拿不到转正所需的样本，按无法取证淘汰")
    elif promote:
        verdict = "promote"
        gap = diff / abs(ns_i) * 100 if ns_i else None
        reason = (f"北极星 {ns_c:.2f} 对 {ns_i:.2f}，高出 {gap:.0f}%" if gap is not None
                  else f"北极星 {ns_c:.2f} 对 {ns_i:.2f}") + "，胜率不低于现役"
        if er_c < er_i:  # 过滤型候选：如实写明入场率低于现役，以及为什么不拦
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


def compute(date=None):
    """只读汇总：总体北极星、按版本、在岗关结论、影子关结论、是否需要强制复盘"""
    reg = load_registry()
    rows = L.journal_parse(JOURNAL)
    act = active_record(reg)
    overall = stats(rows)
    pnls = entered_pnls(rows)
    last10 = [p for _, p in pnls[-10:]]
    overall["last10_win_rate"] = round(sum(1 for p in last10 if p > 0) / len(last10), 3) if last10 else 0.0
    overall["meets_targets"] = bool(overall["win_rate"] >= TARGET_WIN_RATE and overall["entry_rate"] >= TARGET_ENTRY_RATE
                                    and overall["violation_count"] == 0)
    groups = {}
    for r in rows:
        groups.setdefault(r["cells"][L.C_VER], []).append(r)
    by_version = {}
    for v in sorted(groups, key=lambda x: int(x[1:]) if x[1:].isdigit() else 10 ** 9):
        by_version[v] = stats(groups[v])
    ver = "v%s" % act["version"] if act else None
    duty = duty_verdict([r for r in rows if r["cells"][L.C_VER] == ver], act)
    shadow = shadow_verdict(rows, load_state(), L.journal_parse(shadow_journal_path()))
    review = bool(overall["consecutive_losses"] >= 3 or (len(last10) == 10 and overall["last10_win_rate"] < 0.7))
    return {"as_of": date or today(), "active_version": ver,
            "definition": "北极星 = 净盈亏点数 ÷ 交易日（= 入场率 × 每笔入场平均盈亏）",
            "overall": overall,
            "targets": {"win_rate": TARGET_WIN_RATE, "entry_rate": TARGET_ENTRY_RATE},
            "by_version": by_version, "duty": duty, "shadow": shadow,
            "review_required": review,
            "review_trigger": ("连亏 3 笔" if overall["consecutive_losses"] >= 3 else
                               ("近 10 笔胜率低于 0.7" if review else ""))}
