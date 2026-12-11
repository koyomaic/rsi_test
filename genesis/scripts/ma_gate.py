#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ma_gate.py — 甲醇周报（ma-weekly）的接管闸门：只读计分、周报合规核对、候选规格校验、按关口规则上下线

背景：用户 2026-12-11 要求「甲醇不等周报攒满 12 期，创世提前接管」。本脚本把玻璃那套
「创世与评估员没有部署权，规格只能由闸门脚本按关口结论替换」的做法套到甲醇周报上。

现役规格由两半组成，创世和评估员都不直接改（智能体定义里已拒绝）：
  智能体规格  ma-weekly.md   甲醇仓 .opencode/agents/ 下
  任务提示词  weekly_ma.md   调度器 prompts/ 下

候选文件放在 genesis/variants/ 下，两半同名配对，版本号写在文件名里：
  ma-weekly.v<N>.<YYYYMMDD-HHMM>.md    智能体规格（必有）
  weekly_ma.v<N>.<YYYYMMDD-HHMM>.md    任务提示词（可选；没有就沿用现役提示词）
  ma-weekly.v<N>.<YYYYMMDD-HHMM>.json   改动说明（必有）：
      {"change_type": "compliance 或 strategy", "hypothesis": "为什么改",
       "fixes": ["要修的核对项编号，如 C4"], "based_on_issue": "依据的那一期，如 20261212"}

用法：
  status                                 逐期计分 + 最新一期合规核对 + 候选状态 + 待处理事项
  due                                    只列待处理事项；有 → 退出码 0，没有 → 1，出错 → 3
  check   --issue <出刊日YYYYMMDD>       核对一期；全部通过 → 0，有未通过项 → 1
  verify  --file <候选规格md> [--prompt <候选提示词md>]
                                         候选校验；通过即登记为待上线候选
  promote --version N --reason "..."     按关口规则决定能否上线（能 → 替换现役两半并存档旧版）
  rollback        --reason "..."         退回上一版
  drop    --version N --reason "..."     放弃一个候选
  waive   --issue D --items C4,C5 --reason "..."
                                         某期的某几项判定为「不改规格」；之后不再催
  review  --issue D --note "..."         记一期已了结周票的复盘；之后不再催

现役规格被闸门以外的改动改过时（两半的校验值与登记的对不上）：status 标出、due 列为待办、promote 拒绝上线，
等用户处理（改回去，或按新内容重新登记基线）。

关口规则（门槛常量见下，可随时调整）：
  合规类（compliance）：最新一期确有未通过的核对项，候选声明的 fixes 与之对得上，且候选已在沙盒
                      重做同一期并全部通过核对（调度器私有目录 data/genesis-ma/state/ 下的 dryrun-v<N>.json、.md、.brief.md）。
  策略类（strategy）：  候选在影子工作区逐期出周报，与现役按同一行情结算（同一目录下的 shadow-v<N>.jsonl）；
                      满 MIN_SHADOW_ISSUES 期双方都已了结、期期合规、净盈亏合计领先现役不少于
                      STRATEGY_MARGIN_POINTS 点，才可上线；满 MAX_SHADOW_ISSUES 期仍未领先即应放弃。

路径约定：甲醇仓、调度器目录只从环境变量读取（GENESIS_MA_HOME / GENESIS_SCHED_HOME），
未设时取本仓库的同级目录；公开仓不写死本机路径。演练用 GENESIS_MA_REGISTRY、GENESIS_MA_VARIANTS、GENESIS_MA_STATE_DIR 把登记簿、候选目录、证据目录指到别处。
"""
import argparse
import datetime as dtm
import glob
import hashlib
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # 公开仓：不在 genesis/scripts/ 下留 __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib as G  # noqa: E402

AGENT_ID = "ma-weekly"
_PARENT = os.path.dirname(G.REPO)
MA_HOME = os.environ.get("GENESIS_MA_HOME") or os.path.join(_PARENT, "ma_researcher")
SCHED_HOME = os.environ.get("GENESIS_SCHED_HOME") or os.path.join(_PARENT, "scheduler")
REGISTRY = os.environ.get("GENESIS_MA_REGISTRY") or G.REGISTRY
VARIANTS = os.environ.get("GENESIS_MA_VARIANTS") or G.VARIANTS
# 候选证据（沙盒重做产物、影子逐期结果、复盘）放调度器私有目录，不进公开仓：
# 周报正文与简讯带商业数据源的内容，而且归档时会对本仓库执行 git add -A。
# 环境变量 GENESIS_MA_STATE_DIR 只供演练把证据改落到别处，正式运行不设。
STATE_DIR = os.environ.get("GENESIS_MA_STATE_DIR") or os.path.join(SCHED_HOME, "data", "genesis-ma", "state")
ARCHIVE = os.path.join(SCHED_HOME, "data", "genesis-ma", "archive")   # 被替换下来的现役文件（调度器私有目录）

MA_SPEC = os.path.join(MA_HOME, ".opencode", "agents", "ma-weekly.md")
MA_PROMPT = os.path.join(SCHED_HOME, "prompts", "weekly_ma.md")
MA_WEEKLY_DIR = os.path.join(MA_HOME, "skill", "ma-outlook", "data", "weekly")   # 逐期留档（与 weekly_validate.py 的 CFG 一致）
MA_INBOX = os.path.join(SCHED_HOME, "data", "inbox")                             # 简讯定稿
MA_LEDGER = os.path.join(SCHED_HOME, "data", "virtual-book", "ma.json")
REVIEWS = os.path.join(STATE_DIR, "reviews.jsonl")

# 关口门槛
MIN_SHADOW_ISSUES = 4           # 策略类候选：至少 4 期影子对照双方都已了结
STRATEGY_MARGIN_POINTS = 20.0   # 策略类候选：对照期净盈亏合计领先现役的点数（甲醇 ATR14 约 116 点）
MAX_SHADOW_ISSUES = 8           # 策略类候选：满 8 期仍未领先即应放弃
BRIEF_MAX = 450                 # 简讯总字数上限（与调度器 weekly_validate.py 一致）

DIRS = ("偏多", "偏空", "中性")
SETTLED_STATES = ("已平", "未触发")
# 「按风控规则不出票」不算规格缺陷：账本回撤停出、上期周票仍在持仓
RULE_NO_TICKET = ("停出", "仍在持仓")
REPORT_HEADINGS = ("## 一、结论", "## 二、供需平衡", "## 三、上周复盘", "## 四、证伪条件与风险")
SOURCE_WORDS = ("隆众", "Wind", "同花顺", "金联创", "交易所", "郑商所", "海关", "统计局", "EIA", "Kpler",
                "Platts", "Argus", "新浪", "东方财富", "卓创", "钢联", "本地")
# 日期：12-10 / 2026-12-10 / 12月10日；排除价位区间（2350-2380）、数量区间（1-2周）、合约对（01-05）
DATE_RE = re.compile(r"(?<![\d.])(?:(?:20\d{2}[-/.])?(?:0?[1-9]|1[0-2])[-/.](?:0?[1-9]|[12]\d|3[01])"
                     r"(?![-/.\d]|个|周|天|年|倍|%|手|步|档|期|点|合约|价差|月差|差价)"
                     r"|\d{1,2}月\d{1,2}日?)")
PROMPT_KEYS = {"RAW_PATH", "DATE", "ISSUE", "BANDS", "HOLDING", "MONTHLY", "REPORT_PATH", "BRIEF_PATH",
               "VALIDATE_CMD", "EXEC_DATE_CN"}
# 智能体规格里必须逐条保留的条款（数据诚信、出票义务、环境与安全）
FROZEN_SPEC = ("事实与推断分开写", "查不到的数据写「无数据」", "结论要敢下",
               "不 git commit / 不 git push", "微信推送由外层脚本负责")
VARIANT_RE = re.compile(r"^(ma-weekly|weekly_ma)\.v(\d+)\.(\d{8}-\d{4})\.md$")
LOCAL_PATH_RE = re.compile(r"(?:/(?:root|home|tmp|Users)/[\w./-]+|[A-Za-z]:[\\/][\w\\/.-]+)")
EMPTY_REG = {"schema": "genesis.registry/1", "note": "", "updated_at": "", "agents": {}, "assets": {}}


# ---------- 基础 ----------
def _num(x):
    if x is None or x == "":
        return None
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def _int(x):
    n = _num(x)
    return int(n) if n is not None and n.is_integer() else None


def jload(path, default):
    """读 JSON；路径为空、文件不存在或读不出来都返回 default"""
    if not path or not os.path.exists(path):
        return default
    try:
        return json.loads(G.read_text(path))
    except (OSError, ValueError):
        return default


def _text(path):
    return G.read_text(path) if path and os.path.exists(path) else None


def now_stamp():
    return dtm.datetime.now().strftime("%Y%m%d-%H%M%S")


def load_reg():
    return G.load_json(REGISTRY, json.loads(json.dumps(EMPTY_REG)))


def save_reg(reg):
    reg["updated_at"] = G.today()
    G.write_text(REGISTRY, json.dumps(reg, ensure_ascii=False, indent=2) + "\n")


def records(reg):
    return reg.setdefault("agents", {}).setdefault(AGENT_ID, [])


def active_record(reg):
    """现役版本 = 该智能体最后一条 active/probation 记录"""
    for rec in reversed(records(reg)):
        if rec.get("status") in G.ACTIVE_STATUSES:
            return rec
    return None


def record_by_version(reg, version):
    for rec in reversed(records(reg)):
        if str(rec.get("version")) == str(version):
            return rec
    return None


def live_drift(reg=None):
    """现役规格的两半与登记时的校验值不一致 = 闸门以外的改动
    （创世与评估员被权限拦着，所以只可能是人工或别的会话改的）；返回被改过的那一半的名单"""
    act = active_record(reg if reg is not None else load_reg()) or {}
    out = []
    for name, path, key in (("甲醇仓的 ma-weekly.md", MA_SPEC, "sha256_spec"),
                            ("调度器的 prompts/weekly_ma.md", MA_PROMPT, "sha256_prompt")):
        if act.get(key) and (not os.path.exists(path) or G.sha256_file(path) != act[key]):
            out.append(name)
    return out


def append_record(reg, **fields):
    """只追加，不改历史记录。goal/metrics 默认沿用该智能体最近一条记录。"""
    recs = records(reg)
    last = recs[-1] if recs else {}
    rec = {"version": None, "parent": None, "status": None, "file": "", "deployed_at": G.today(),
           "last_eval_at": None, "goal": last.get("goal"), "metrics": last.get("metrics"),
           "eval": None, "note": ""}
    rec.update(fields)
    recs.append(rec)
    return rec


def variant_paths(version):
    """某版本号的候选文件 → {"spec", "stamp", "prompt" 或 None, "meta" 或 None}；没有规格文件返回 None"""
    spec = [p for p in sorted(glob.glob(os.path.join(VARIANTS, f"ma-weekly.v{version}.*.md")))
            if VARIANT_RE.match(os.path.basename(p))]
    if not spec:
        return None
    stamp = VARIANT_RE.match(os.path.basename(spec[-1])).group(3)
    prompt = os.path.join(VARIANTS, f"weekly_ma.v{version}.{stamp}.md")
    meta = os.path.join(VARIANTS, f"ma-weekly.v{version}.{stamp}.json")
    return {"spec": spec[-1], "stamp": stamp,
            "prompt": prompt if os.path.exists(prompt) else None,
            "meta": meta if os.path.exists(meta) else None}


def _rel(path):
    """仓库内的路径写成相对路径（打印用）；仓库外的原样显示"""
    try:
        return os.path.relpath(path, G.REPO) if os.path.abspath(path).startswith(G.REPO + os.sep) else path
    except ValueError:
        return path


def shadow_rows(version):
    return G.read_jsonl(os.path.join(STATE_DIR, f"shadow-v{version}.jsonl"))


# ---------- 周报合规核对 ----------
def check_issue(doc, report=None, brief=None):
    """一期周报产物的合规核对 → [{"id", "name", "ok", "detail"}]
    report / brief 传 None 表示这一项不核对；传 None 以外的值就按文本核对（缺失按不通过计）。"""
    res = []

    def add(cid, name, ok, detail=""):
        res.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})

    d = doc if isinstance(doc, dict) else {}
    view = d.get("方向")
    add("C1", "方向三选一", view in DIRS, f"方向={view!r}")
    text = str(d.get("研判") or "").strip()
    add("C2", "研判有内容", len(text) >= 20, f"{len(text)} 字")
    fals = str(d.get("证伪条件") or "").strip()
    add("C3", "证伪条件有内容", len(fals) >= 8, f"{len(fals)} 字")
    has_date = bool(DATE_RE.search(text))
    add("C4", "研判里的事实带日期", has_date, "" if has_date else "研判里没写到任何日期")
    tk = d.get("ticket") if isinstance(d.get("ticket"), dict) else {}
    side = tk.get("side") if tk.get("side") in ("多", "空") else None
    typ, reason = str(tk.get("type") or ""), str(tk.get("reason") or "")
    if view == "中性":
        add("C6", "中性不出票", side is None, "方向中性却出了票" if side else "")
    elif view in ("偏多", "偏空"):
        want = "多" if view == "偏多" else "空"
        ok, why = bool(side), "有方向却没出成周票"
        if not side and typ == "不出票" and any(w in reason for w in RULE_NO_TICKET):
            ok, why = True, "按风控规则不出票：" + reason
        elif ok:
            ok = side == want
            why = "" if ok else f"方向{view}，周票却是{side}单"
        if ok and side:
            stop, entry = _num(tk.get("stop")), _num(tk.get("entry"))
            target, sign = _num(tk.get("target")), (1 if side == "多" else -1)
            if typ not in ("限价", "开盘市价"):
                ok, why = False, f"票型读不出来：{typ!r}"
            elif typ == "限价" and entry is None:
                ok, why = False, "限价票缺进场价"
            elif stop is None or target is None:
                ok, why = False, "缺止损价或目标价"
            elif typ == "限价" and not (sign * (target - entry) > 0 and sign * (entry - stop) > 0):
                ok, why = False, "限价票的进场、止损、目标价位方向不对"
            elif typ == "开盘市价" and sign * (target - stop) <= 0:
                ok, why = False, "开盘市价票的止损价与目标价应在进场价的两侧"
            elif typ == "限价" and not 1 <= (_int(tk.get("valid_days")) or 0) <= 5:
                ok, why = False, "限价单有效天数应为 1~5 的整数"
            elif not 1 <= (_int(tk.get("hold_days")) or 0) <= 10:
                ok, why = False, "最长持有天数应为 1~10 的整数"
        add("C6", "有方向必出票且周票齐全", ok, why)
    if report is not None:
        miss = [h for h in REPORT_HEADINGS if h not in report]
        add("C8", "周报正文四个小节齐全", bool(report.strip()) and not miss,
            "周报正文文件缺失" if not report.strip() else ("缺小节：" + "、".join(h[3:] for h in miss) if miss else ""))
        srcs = sorted({w for w in SOURCE_WORDS if w in report})
        add("C5", "周报正文的数据带出处", bool(srcs),
            "周报正文文件缺失" if not report.strip() else ("、".join(srcs) if srcs else "正文没写到任何数据出处"))
    if brief is not None:
        n = len(re.sub(r"\s", "", brief))
        add("C7", f"简讯齐全且不超过 {BRIEF_MAX} 字", 0 < n <= BRIEF_MAX,
            "简讯文件缺失" if n == 0 else f"{n} 字")
    return res


def issue_files(dk):
    """一期周报的三个产物：周票留档 JSON、周报正文、简讯定稿（找不到的为 None）"""
    doc_p = os.path.join(MA_WEEKLY_DIR, f"weekly_ticket_{dk}.json")
    report_p = None
    for p in sorted(glob.glob(os.path.join(MA_WEEKLY_DIR, "weekly_*.md"))):
        if re.sub(r"\D", "", os.path.basename(p))[:8] == dk:
            report_p = p
    brief_p = os.path.join(MA_INBOX, f"ma_weekly_{dk}.md")
    return (doc_p if os.path.exists(doc_p) else None, report_p,
            brief_p if os.path.exists(brief_p) else None)


def check_files(dk):
    doc_p, report_p, brief_p = issue_files(dk)
    return check_issue(jload(doc_p, {}), _text(report_p) or "", _text(brief_p) or "")


def ledger_rows():
    doc = jload(MA_LEDGER, {})
    rows = doc.get("rows") if isinstance(doc, dict) else doc
    return [r for r in (rows or []) if isinstance(r, dict) and r.get("src") == "周票"]


def points_of(row):
    """一行已了结的周票账本 → 盈亏点数（未触发记 0；其余读不出返回 None）"""
    if row.get("state") == "未触发":
        return 0.0
    if row.get("state") != "已平":
        return None
    ent, ext = _num(row.get("entry_price")), _num(row.get("exit_price"))
    if ent is None or ext is None:
        return None
    return (1 if row.get("side") == "多" else -1) * (ext - ent)


def issues():
    """逐期：出刊日、方向、周票、账本状态、是否了结、盈亏点数（升序）"""
    rows = ledger_rows()
    out = []
    for p in sorted(glob.glob(os.path.join(MA_WEEKLY_DIR, "weekly_ticket_*.json"))):
        m = re.search(r"weekly_ticket_(\d{8})\.json$", p)
        if not m:
            continue
        dk = m.group(1)
        doc = jload(p, {})
        if not isinstance(doc, dict):
            doc = {}
        tk = doc.get("ticket") if isinstance(doc.get("ticket"), dict) else {}
        side = tk.get("side") if tk.get("side") in ("多", "空") else None
        view = doc.get("方向")
        item = {"issue": dk, "direction": view, "side": side, "type": tk.get("type"),
                "entry": tk.get("entry"), "stop": tk.get("stop"), "target": tk.get("target"),
                "void_reason": tk.get("reason") if (side is None and view in ("偏多", "偏空")) else None,
                "state": None, "settled": False, "points": None}
        if side:
            key = "ma|W" + str(doc.get("exec_date") or "").replace("-", "")
            row = next((r for r in rows if r.get("key") == key), None)
            item["state"] = (row or {}).get("state") or "未入账"
            if row is not None and row.get("state") in SETTLED_STATES:
                item.update(settled=True, points=points_of(row))
        else:
            item.update(state="周票作废" if view in ("偏多", "偏空") else "无票", settled=True, points=0.0)
        out.append(item)
    return out


def score(rows):
    settled = [r for r in rows if r["settled"]]
    tickets = [r for r in rows if r["side"]]
    closed = [r for r in settled if r["state"] == "已平"]
    pts = [r["points"] for r in settled if r["points"] is not None]
    net = sum(pts)
    return {"issues": len(rows), "settled": len(settled), "tickets": len(tickets), "closed": len(closed),
            "wins": sum(1 for r in closed if (r["points"] or 0) > 0), "voided": sum(1 for r in rows if r["state"] == "周票作废"),
            "net_points": round(net, 1), "per_issue": round(net / len(pts), 2) if pts else None}


# ---------- 状态与待处理 ----------
def _dryrun_result(version):
    """沙盒重做一期的产物与核对结果：{"exists", "issue", "checks"}"""
    dry = os.path.join(STATE_DIR, f"dryrun-v{version}.json")
    if not os.path.exists(dry):
        return {"exists": False, "issue": None, "checks": []}
    doc = jload(dry, {})
    stem = os.path.join(STATE_DIR, f"dryrun-v{version}")
    report = _text(stem + ".md") or ""
    brief = _text(stem + ".brief.md") or ""
    return {"exists": True, "issue": re.sub(r"\D", "", str((doc or {}).get("issued") or ""))[:8] or None,
            "checks": check_issue(doc, report, brief)}


def promote_blockers(rec, reg=None, live_fails=None):
    """按关口规则列出还不能上线的原因；空列表 = 可以上线"""
    v = str(rec.get("version"))
    out = []
    drift = live_drift(reg)
    if drift:
        out.append("现役规格与登记不一致（" + "、".join(drift) + " 被闸门以外的改动改过），等用户处理后再上线")
    paths = variant_paths(v)
    if paths is None:
        return out + [f"找不到 v{v} 的候选规格文件"]
    ctype = rec.get("change_type")
    fixes = [str(x) for x in (rec.get("fixes") or [])]
    if ctype == "compliance":
        if live_fails is None:
            live_fails = (collect(reg or load_reg()).get("latest") or {}).get("fail_ids", [])
        if not live_fails:
            out.append("最新一期周报合规核对全部通过，没有需要修复的缺陷")
        if not fixes:
            out.append("改动说明未写要修的核对项")
        if live_fails and not set(fixes) & set(live_fails):
            out.append(f"要修的核对项（{'、'.join(fixes) or '未写'}）与最新一期实际未通过的项（{'、'.join(live_fails)}）对不上")
        dry = _dryrun_result(v)
        if not dry["exists"]:
            out.append(f"缺少沙盒重做产物（{_rel(os.path.join(STATE_DIR, 'dryrun-v' + v + '.json'))}）")
        else:
            based = str(rec.get("based_on_issue") or "")
            if based and dry["issue"] != based:
                out.append(f"沙盒重做的不是第 {based} 期（产物里写的是第 {dry['issue'] or '？'} 期）")
            bad = [c["id"] + " " + c["name"] for c in dry["checks"] if not c["ok"]]
            if bad:
                out.append("沙盒重做的周报未通过核对：" + "、".join(bad))
    elif ctype == "strategy":
        rows = shadow_rows(v)
        live = {r["issue"]: r for r in issues()}
        common = [r for r in rows if r.get("settled") and live.get(r.get("issue"), {}).get("settled")]
        if len(common) < MIN_SHADOW_ISSUES:
            out.append(f"影子对照证据不足：双方已了结 {len(common)} 期，满 {MIN_SHADOW_ISSUES} 期才能判定")
        bad = [str(r.get("issue")) for r in rows if r.get("fail_ids")]
        if bad:
            out.append("影子周报有未通过合规核对的期次：" + "、".join(bad[:6]))
        if len(common) >= MIN_SHADOW_ISSUES and not bad:
            cand = sum(float(r.get("points") or 0) for r in common)
            base = sum(float(live[r["issue"]]["points"] or 0) for r in common)
            if cand - base < STRATEGY_MARGIN_POINTS:
                out.append(f"对照期净盈亏合计 候选 {cand:+.1f} 点、现役 {base:+.1f} 点，领先不足 {STRATEGY_MARGIN_POINTS:g} 点")
    else:
        out.append("改动说明里的 change_type 只能是 compliance 或 strategy")
    return out


def candidate_view(rec, reg=None, live_fails=None):
    v = str(rec.get("version"))
    paths = variant_paths(v) or {}
    dry = _dryrun_result(v)
    return {"version": v, "status": rec.get("status"), "change_type": rec.get("change_type"),
            "hypothesis": rec.get("note"), "fixes": rec.get("fixes") or [],
            "based_on_issue": rec.get("based_on_issue"),
            "spec": os.path.basename(paths.get("spec") or ""),
            "prompt": os.path.basename(paths.get("prompt") or ""),
            "dry_run": dry["exists"], "dry_run_pass": dry["exists"] and all(c["ok"] for c in dry["checks"]),
            "shadow_issues": len(shadow_rows(v)),
            "blockers": promote_blockers(rec, reg, live_fails)}


def collect(reg=None):
    """只读汇总：逐期计分、最新一期合规核对、现役与候选"""
    reg = reg if reg is not None else load_reg()
    rows = issues()
    latest = None
    if rows:
        res = check_files(rows[-1]["issue"])
        latest = {"issue": rows[-1]["issue"], "compliance": res, "fail_ids": [c["id"] for c in res if not c["ok"]]}
    act = active_record(reg) or {}
    cands = [candidate_view(r, reg, (latest or {}).get("fail_ids", [])) for r in records(reg)
             if r.get("status") == "candidate" and str(r.get("version")) != str(act.get("version"))
             and record_by_version(reg, r.get("version")) is r]
    return {"agent": AGENT_ID, "active": act or None, "issues": rows, "score": score(rows), "latest": latest,
            "candidates": cands, "drift": live_drift(reg),
            "live": {"spec_sha256": G.sha256_file(MA_SPEC) if os.path.exists(MA_SPEC) else None,
                     "prompt_sha256": G.sha256_file(MA_PROMPT) if os.path.exists(MA_PROMPT) else None}}


def due_items(reg=None, st=None):
    """创世该做的事；做过（登记了候选、已上线、已判定不改、已复盘、影子已出该期）就不再列"""
    reg = reg if reg is not None else load_reg()
    st = st if st is not None else collect(reg)
    items = []
    lt = st["latest"]
    for name in st.get("drift") or []:
        items.append({"kind": "drift",
                      "text": f"现役规格与登记不一致：{name} 被闸门以外的改动改过——不归你修，照实记录并提请用户处理"})
    if lt and lt["fail_ids"]:
        covered = set()
        for r in records(reg):
            if str(r.get("based_on_issue") or "") == lt["issue"] and r.get("status") in ("candidate", "probation", "waived"):
                covered |= {str(x) for x in (r.get("fixes") or [])}
        left = [c for c in lt["compliance"] if not c["ok"] and c["id"] not in covered]
        if left:
            items.append({"kind": "compliance", "issue": lt["issue"],
                          "text": f"第 {lt['issue']} 期合规待修：" + "、".join(f"{c['id']} {c['name']}" for c in left)})
    reviewed = {str(r.get("issue")) for r in G.read_jsonl(REVIEWS)}
    for r in st["issues"]:
        if r["side"] and r["settled"] and r["issue"] not in reviewed:
            pts = "—" if r["points"] is None else f"{r['points']:+.1f} 点"
            items.append({"kind": "review", "issue": r["issue"],
                          "text": f"第 {r['issue']} 期周票已了结（{r['state']}，{pts}），尚未复盘"})
    newest = st["issues"][-1]["issue"] if st["issues"] else None
    for c in st["candidates"]:
        if c["change_type"] == "strategy" and newest and newest not in {str(r.get("issue")) for r in shadow_rows(c["version"])}:
            items.append({"kind": "shadow", "version": c["version"],
                          "text": f"候选 v{c['version']} 还没在影子上出第 {newest} 期"})
    return items


# ---------- 候选校验 ----------
def frozen_prompt_lines(text):
    """任务提示词里不许改的部分：研判数据格式（第一节）、出票与结算规则（第二节第 5 条之前）、简讯规则（第四节）"""
    out, zone, seen5 = [], "head", False
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("### 二、"):
            zone, seen5 = "two", False
        elif line.startswith("### 三、"):
            zone = "three"
        elif line.startswith("### 四、"):
            zone = "four"
        if zone == "two" and re.match(r"^5\. ", line):
            seen5 = True
        if zone in ("head", "four") or (zone == "two" and not seen5):
            out.append(line)
    return out


def lint_spec(text):
    errs = []
    fm, body = G.split_frontmatter(text)
    if fm is None or "description:" not in fm or "mode:" not in fm:
        errs.append("智能体规格缺 frontmatter（description / mode）")
    if fm and "permissions" in fm:
        errs.append("智能体规格不得自带 permissions 段")
    lines = [ln.strip() for ln in (body or "").splitlines()]
    for key in FROZEN_SPEC:
        if not any(ln.startswith("- ") and key in ln for ln in lines):
            errs.append(f"智能体规格缺少必备条款：{key}")
    if len([ln for ln in lines if ln]) < 5:
        errs.append("智能体规格正文过短")
    if LOCAL_PATH_RE.search(text):
        errs.append("智能体规格里不得写本机路径")
    return errs


def lint_prompt(text, base=None):
    errs = []
    used = set(re.findall(r"\{([A-Z_]+)\}", text))
    unk = sorted(used - PROMPT_KEYS)
    if unk:
        errs.append("任务提示词出现未知占位符：" + "、".join(unk))
    for key in ("RAW_PATH", "REPORT_PATH", "BRIEF_PATH", "BANDS", "EXEC_DATE_CN", "ISSUE", "DATE"):
        if "{" + key + "}" not in text:
            errs.append(f"任务提示词缺少占位符 {{{key}}}")
    if base is not None and frozen_prompt_lines(base) != frozen_prompt_lines(text):
        errs.append("任务提示词的冻结段被改动（研判数据格式、出票与结算规则、简讯规则不得改；"
                    "可改的是第二节第 5 条起和第三节周报正文的结构）")
    if LOCAL_PATH_RE.search(text):
        errs.append("任务提示词里不得写本机路径")
    return errs


def verify(spec_path, prompt_path=None):
    """候选校验：文件名、冻结段、改动说明；通过即登记为待上线候选"""
    m = VARIANT_RE.match(os.path.basename(spec_path or ""))
    if not m or m.group(1) != "ma-weekly":
        return {"ok": False, "version": None, "errors": [f"候选规格文件名应为 ma-weekly.v<版本号>.<YYYYMMDD-HHMM>.md，现在是 {os.path.basename(spec_path or '')}"]}
    version = int(m.group(2))
    errs = []
    if not os.path.exists(MA_SPEC) or not os.path.exists(MA_PROMPT):
        return {"ok": False, "version": version,
                "errors": ["找不到现役的甲醇规格或任务提示词（检查 GENESIS_MA_HOME / GENESIS_SCHED_HOME）"]}
    reg = load_reg()
    if record_by_version(reg, version) is not None:
        errs.append(f"版本号 v{version} 已被登记过，换一个新的版本号")
    spec_live, prompt_live = G.read_text(MA_SPEC), G.read_text(MA_PROMPT)
    if prompt_path and not os.path.exists(prompt_path):
        return {"ok": False, "version": version, "errors": [f"找不到候选提示词文件：{os.path.basename(prompt_path)}"]}
    spec = G.read_text(spec_path)
    errs += lint_spec(spec)
    prompt = G.read_text(prompt_path) if prompt_path else prompt_live
    errs += lint_prompt(prompt, prompt_live)
    meta_p = os.path.join(VARIANTS, f"ma-weekly.v{version}.{m.group(3)}.json")
    meta = jload(meta_p, None)
    if not isinstance(meta, dict):
        errs.append(f"缺少改动说明文件 {os.path.basename(meta_p)}（change_type / hypothesis / fixes）")
        meta = {}
    if meta.get("change_type") not in ("compliance", "strategy"):
        errs.append("改动说明里的 change_type 只能是 compliance 或 strategy")
    if not str(meta.get("hypothesis") or "").strip():
        errs.append("改动说明缺 hypothesis（为什么改）")
    if meta.get("change_type") == "compliance" and not (meta.get("fixes") or []):
        errs.append("合规类改动必须在 fixes 里写明要修的核对项编号")
    if spec == spec_live and not prompt_path:
        errs.append("候选规格与现役完全相同，没有改动")
    if prompt_path and prompt == prompt_live and spec == spec_live:
        errs.append("候选规格与提示词都与现役完全相同，没有改动")
    out = {"ok": not errs, "version": version, "spec": os.path.basename(spec_path),
           "prompt": os.path.basename(prompt_path) if prompt_path else "（沿用现役）",
           "change_type": meta.get("change_type"), "errors": errs,
           "spec_sha256": G.sha256_file(spec_path),
           "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest()}
    if out["ok"]:
        append_record(reg, version=str(version), parent=str((active_record(reg) or {}).get("version")), status="candidate",
                      file="genesis/variants/" + out["spec"] + (" + genesis/variants/" + out["prompt"] if prompt_path else ""),
                      note=str(meta.get("hypothesis"))[:200], gate="ma-gate", trigger="candidate",
                      change_type=meta.get("change_type"), fixes=[str(x) for x in (meta.get("fixes") or [])],
                      based_on_issue=str(meta.get("based_on_issue") or "") or None)
        save_reg(reg)
        out["registered"] = True
    return out


# ---------- 上线 / 回退 / 放弃 / 不改 / 复盘 ----------
def promote(version, reason):
    reg = load_reg()
    rec = record_by_version(reg, version)
    if rec is None or rec.get("status") != "candidate":
        return {"ok": False, "version": str(version), "errors": [f"v{version} 不是待上线的候选（先 verify）"]}
    blockers = promote_blockers(rec, reg)
    if blockers:
        return {"ok": False, "version": str(version), "errors": blockers}
    paths = variant_paths(version)
    spec_new = G.read_text(paths["spec"])
    prompt_new = G.read_text(paths["prompt"]) if paths.get("prompt") else G.read_text(MA_PROMPT)
    parent = str((active_record(reg) or {}).get("version") or "0")
    # 先把现役两半存档到调度器私有目录，再替换；两半各自原子写入
    arc = os.path.join(ARCHIVE, f"v{parent}-{now_stamp()}")
    G.write_text(os.path.join(arc, "ma-weekly.md"), G.read_text(MA_SPEC))
    G.write_text(os.path.join(arc, "weekly_ma.md"), G.read_text(MA_PROMPT))
    G.write_text(MA_SPEC, spec_new)
    G.write_text(MA_PROMPT, prompt_new)
    append_record(reg, version=str(version), parent=parent, status="probation", file=rec.get("file"),
                  note=str(reason)[:200], gate="ma-gate", trigger="promote", replaces=parent,
                  change_type=rec.get("change_type"), fixes=rec.get("fixes"),
                  based_on_issue=rec.get("based_on_issue"),
                  sha256_spec=G.sha256_file(MA_SPEC), sha256_prompt=G.sha256_file(MA_PROMPT))
    save_reg(reg)
    return {"ok": True, "version": str(version), "replaces": parent}


def rollback(reason):
    reg = load_reg()
    act = active_record(reg) or {}
    cur, parent = str(act.get("version") or "0"), str(act.get("replaces") or "0")
    arcs = sorted(glob.glob(os.path.join(ARCHIVE, f"v{parent}-*")))
    if not arcs:
        return {"ok": False, "version": cur, "errors": [f"现役 v{cur} 没有可退回的上一版存档"]}
    G.write_text(MA_SPEC, G.read_text(os.path.join(arcs[-1], "ma-weekly.md")))
    G.write_text(MA_PROMPT, G.read_text(os.path.join(arcs[-1], "weekly_ma.md")))
    append_record(reg, version=parent, parent=cur, status="probation", file=act.get("file"),
                  note=str(reason)[:200], gate="ma-gate", trigger="rollback", replaces=cur,
                  sha256_spec=G.sha256_file(MA_SPEC), sha256_prompt=G.sha256_file(MA_PROMPT))
    save_reg(reg)
    return {"ok": True, "version": parent, "replaces": cur}


def drop(version, reason):
    reg = load_reg()
    rec = record_by_version(reg, version)
    if rec is None or rec.get("status") != "candidate":
        return {"ok": False, "version": str(version), "errors": [f"v{version} 不是待上线的候选"]}
    append_record(reg, version=str(version), parent=rec.get("parent"), status="retired", file=rec.get("file"),
                  note=str(reason)[:200], gate="ma-gate", trigger="drop")
    save_reg(reg)
    return {"ok": True, "version": str(version)}


def waive(issue, items, reason):
    reg = load_reg()
    res = check_files(issue)
    bad = {c["id"] for c in res if not c["ok"]}
    if not any(r["issue"] == issue for r in issues()):
        return {"ok": False, "version": issue, "errors": [f"没有第 {issue} 期的周报留档"]}
    if not bad:
        return {"ok": False, "version": issue, "errors": [f"第 {issue} 期合规核对全部通过，不需要判定"]}
    items = [x.strip().upper() for x in items if x.strip()]
    miss = [x for x in items if x not in bad]
    if not items or miss:
        return {"ok": False, "version": issue,
                "errors": [f"要判定的核对项应对应第 {issue} 期实际未通过的项（{'、'.join(sorted(bad))}），对不上的：{'、'.join(miss) or '未写'}"]}
    append_record(reg, version=str((active_record(reg) or {}).get("version") or "0"), status="waived",
                  note=str(reason)[:200], gate="ma-gate", trigger="waive", based_on_issue=issue, fixes=items)
    save_reg(reg)
    return {"ok": True, "version": issue}


def review(issue, note):
    row = next((r for r in issues() if r["issue"] == issue), None)
    if row is None:
        return {"ok": False, "version": issue, "errors": [f"没有第 {issue} 期的周报留档"]}
    if not (row["side"] and row["settled"]):
        return {"ok": False, "version": issue, "errors": [f"第 {issue} 期没有已了结的周票（账本状态：{row['state']}），不用复盘"]}
    if not str(note or "").strip():
        return {"ok": False, "version": issue, "errors": ["复盘要写 note（对错在哪、下次改什么）"]}
    G.append_jsonl(REVIEWS, {"issue": issue, "side": row["side"], "state": row["state"], "points": row["points"],
                             "direction": row["direction"], "note": str(note)[:600], "at": dtm.datetime.now().strftime("%Y-%m-%d %H:%M")})
    return {"ok": True, "version": issue}


# ---------- 输出 ----------
def _pt(x):
    return "—" if x is None else f"{x:+.1f}"


def _ids(res):
    bad = [f"{c['id']} {c['name']}" for c in res if not c["ok"]]
    return "" if not bad else "未过 " + "、".join(bad)


def print_status(st, items):
    sc, act = st["score"], st["active"]
    print(f"甲醇周报 {AGENT_ID}｜现役 v{(act or {}).get('version') or '0'}｜已出刊 {sc['issues']} 期（已了结 {sc['settled']} 期）｜"
          f"周票 {sc['tickets']} 张（已平 {sc['closed']}、胜 {sc['wins']}、作废 {sc['voided']}）｜"
          f"净盈亏 {_pt(sc['net_points'])} 点｜每期 {'—' if sc['per_issue'] is None else format(sc['per_issue'], '+.2f')} 点")
    if st.get("drift"):
        print("现役规格与登记不一致：" + "、".join(st["drift"]) + " 被闸门以外的改动改过（暂停上线，等用户处理）")
    for r in st["issues"]:
        tk = f"{r['type']}{'多' if r['side'] == '多' else '空' if r['side'] == '空' else ''}单" if r["side"] else "不出票"
        print(f"  第 {r['issue']} 期：{r['direction'] or '—'}｜{tk}｜账本 {r['state']}｜"
              f"{'未了结' if not r['settled'] else _pt(r['points']) + ' 点'}")
    lt = st["latest"]
    print(f"合规核对（第 {lt['issue']} 期）：{_ids(lt['compliance']) or '全部通过'}" if lt else "合规核对：还没有出过周报")
    if st["candidates"]:
        for c in st["candidates"]:
            prog = (f"沙盒重做：{'已通过' if c['dry_run_pass'] else '未做或未过'}" if c["change_type"] == "compliance"
                    else f"影子对照：{c['shadow_issues']} 期")
            print(f"候选 v{c['version']}（{c['change_type']}）{c['spec']}｜{prog}"
                  + ("｜还差：" + "；".join(c["blockers"]) if c["blockers"] else "｜可上线"))
    else:
        print("候选：无")
    if items:
        print("待处理：")
        for it in items:
            print("  - " + it["text"])
    else:
        print("待处理：无")


def main():
    ap = argparse.ArgumentParser(description="甲醇周报接管闸门")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("status").add_argument("--json", action="store_true")
    sub.add_parser("due").add_argument("--json", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("--issue", required=True, help="出刊日 YYYYMMDD")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("verify")
    p.add_argument("--file", required=True)
    p.add_argument("--prompt")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("promote")
    p.add_argument("--version", required=True)
    p.add_argument("--reason", required=True)
    sub.add_parser("rollback").add_argument("--reason", required=True)
    p = sub.add_parser("drop")
    p.add_argument("--version", required=True)
    p.add_argument("--reason", required=True)
    p = sub.add_parser("waive")
    p.add_argument("--issue", required=True)
    p.add_argument("--items", required=True, help="核对项编号，逗号分隔，如 C4,C8")
    p.add_argument("--reason", required=True)
    p = sub.add_parser("review")
    p.add_argument("--issue", required=True)
    p.add_argument("--note", required=True)
    a = ap.parse_args()
    if a.cmd == "status":
        reg = load_reg()
        st = collect(reg)
        items = due_items(reg, st)
        if a.json:
            print(json.dumps(dict(st, due=items), ensure_ascii=False, indent=1))
        else:
            print_status(st, items)
        return 0
    if a.cmd == "due":
        items = due_items()
        if a.json:
            print(json.dumps(items, ensure_ascii=False, indent=1))
        else:
            print("\n".join("  - " + it["text"] for it in items) if items else "甲醇周报：无待处理事项")
        return 0 if items else 1
    if a.cmd == "check":
        if not any(r["issue"] == a.issue for r in issues()):
            res = [{"id": "--", "name": "没有这一期的周报留档", "ok": False, "detail": a.issue}]
        else:
            res = check_files(a.issue)
        if a.json:
            print(json.dumps({"issue": a.issue, "compliance": res, "fail_ids": [c["id"] for c in res if not c["ok"]]},
                             ensure_ascii=False, indent=1))
        else:
            print(f"第 {a.issue} 期合规核对：" + (_ids(res) or "全部通过"))
        return 0 if all(c["ok"] for c in res) else 1
    if a.cmd == "verify":
        out = verify(a.file, a.prompt)
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
        elif out["ok"]:
            print(f"候选 v{out['version']} 校验通过" + ("，已登记为待上线候选" if out.get("registered") else ""))
        else:
            print("候选校验未通过：\n  " + "\n  ".join(out["errors"]))
        return 0 if out["ok"] else 1
    if a.cmd in ("promote", "rollback", "drop", "waive", "review"):
        if a.cmd == "promote":
            out = promote(a.version, a.reason)
        elif a.cmd == "rollback":
            out = rollback(a.reason)
        elif a.cmd == "drop":
            out = drop(a.version, a.reason)
        elif a.cmd == "waive":
            out = waive(a.issue, a.items.split(","), a.reason)
        else:
            out = review(a.issue, a.note)
        if out["ok"]:
            done = {"promote": "已上线", "rollback": "已回退到", "drop": "已放弃候选", "waive": "已判定不改规格", "review": "已记复盘"}
            print(f"{done[a.cmd]}：{out['version']}" + (f"（接替 v{out['replaces']}）" if a.cmd in ("promote", "rollback") else ""))
            return 0
        print(f"{a.cmd} 未执行：\n  " + "\n  ".join(out["errors"]))
        return 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:  # 闸门出错不算「无事可做」：退出码 3，外层按非致命告警处理
        print(f"ma_gate 出错：{type(e).__name__}: {str(e)[:200]}", file=sys.stderr)
        sys.exit(3)
