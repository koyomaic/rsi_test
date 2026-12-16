#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deploy.py — 创世三道关的唯一执行入口（确定性脚本）

创世智能体与评估员都没有部署权。现役规格文件 .opencode/agents/glass-researcher.md、
版本登记（genesis/registry.json，只追加）与影子对照状态，只由本脚本按规则改动。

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
  fix-apply --request F                    修复关：故障记录核实通过才替换规格
  diff --candidate F                       评估员用的确定性比对（只读）
  lint                                     工作区台账 / 指标文件 / 最新日报格式校验（只读）
  fingerprint [--save F] [--compare F]     主仓库内容指纹（调度脚本用来发现影子会话改动了主仓库）

三道关的共同底线：两个冻结段逐字不变；frontmatter 里 permissions 之外逐字不变；
权限只许在 glass/ 范围内新增放行或新增收紧，不得删除拒绝规则。
修复关另要求：参数基线原样保留，且故障记录能被脚本核实（见 FAULT_TYPES）。

路径约定：影子工作区只从环境变量 GENESIS_SHADOW_HOME 读取（公开仓不写死本机路径）。
"""
import argparse
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True  # 公开仓：不在 genesis/scripts/ 下留 __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_lib as G  # noqa: E402

SHADOW_SPEC = os.path.join(".opencode", "agents", G.AGENT_ID + ".md")
# 每晚从主仓库复制到影子工作区的参照物。一律复制、不做符号链接：影子会话改不到主仓库。
SYNC_ITEMS = ("glass/scripts", "glass/skills", "glass/research", "glass/data-cache",
              "glass/framework.md", "glass/README.md", "README.md", "agent-self-evolution.md")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")
GATE_LABEL = {"duty": "在岗关", "manual": "人工回滚", "demote": "退回影子"}


# ---------- 输出 ----------
def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))


def fail(msg, code=1, **extra):
    emit(dict({"ok": False, "error": msg}, **extra))
    sys.exit(code)


def now_iso():
    return dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


# ---------- 路径与文件 ----------
def shadow_home(need=True):
    """影子工作区（环境变量传入）；与主仓库互相包含即为非法"""
    raw = os.environ.get("GENESIS_SHADOW_HOME", "")
    if not raw:
        if need:
            fail("未设置环境变量 GENESIS_SHADOW_HOME（影子工作区路径由调度脚本传入）", 2)
        return None
    home = os.path.abspath(raw)
    if home == G.REPO or home.startswith(G.REPO + os.sep) or G.REPO.startswith(home + os.sep):
        fail("影子工作区不能与主仓库互相包含", 2)
    return home


def inside_repo(path, what):
    """把用户给的路径解析成仓库内路径；越出仓库或指向现役文件即拒绝"""
    p = os.path.abspath(path)
    if not p.startswith(G.REPO + os.sep):
        fail(f"{what}必须位于仓库内：{path}", 2)
    if os.path.normpath(p) == os.path.normpath(G.ACTIVE_FILE):
        fail(f"{what}不能直接指向现役规格文件（改动请写成草稿）", 2)
    return p


def active_text():
    return G.read_text(G.ACTIVE_FILE) if os.path.exists(G.ACTIVE_FILE) else None


def active_rows(reg=None):
    """(registry, 现役记录, 主台账全部行, 主台账中规格版本=现役的行)"""
    reg = reg or G.load_registry()
    act = G.active_record(reg)
    rows = G.L.journal_parse(G.JOURNAL)
    ver = "v%s" % act["version"] if act else None
    return reg, act, rows, [r for r in rows if r["cells"][G.L.C_VER] == ver]


def max_version(reg):
    vs = [r.get("version") for r in G.records(reg) if isinstance(r.get("version"), int)]
    return max(vs) if vs else 0


def stamp_version(text, version):
    """把规格正文两处版本自述改成脚本分配的版本号（只动自述里的数字，注释里的历史记录不动）"""
    return G.stamp_self_version(text, version)


def archive_spec(src, version):
    """规格存为不可变存档（文件名含版本与时刻），返回仓库相对路径"""
    os.makedirs(G.VARIANTS, exist_ok=True)
    stem = f"{G.AGENT_ID}.v{version}.{dt.datetime.now():%Y%m%d-%H%M%S}"
    dst, n = os.path.join(G.VARIANTS, stem + ".md"), 2
    while os.path.exists(dst):
        dst = os.path.join(G.VARIANTS, f"{stem}-{n}.md")
        n += 1
    shutil.copyfile(src, dst)
    return G.rel_path(dst)


def install_spec(src):
    """把不可变存档逐字节装为现役规格文件"""
    os.makedirs(os.path.dirname(G.ACTIVE_FILE), exist_ok=True)
    shutil.copyfile(src, G.ACTIVE_FILE)


def archive_fields(src):
    return {"sha256": G.sha256_file(src), "source_file": G.rel_path(src)} if src else {}


# ---------- 三道关的共同检查 ----------
def gate_problems(base, cand, kind):
    """候选规格相对现役的违规点（空列表 = 通过）。kind='fix' 修复关（参数不得动）；'shadow' 影子关"""
    if not cand or not cand.strip():
        return ["候选规格为空"]
    if base is None:
        return ["读不到现役规格文件"]
    probs = []
    changed = G.frozen_changed(base, cand)
    if changed:
        probs.append("冻结段被改动：" + "、".join(changed))
    bf, bb = G.split_frontmatter(base)
    cf, cb = G.split_frontmatter(cand)
    if cf is None or bb is None or cb is None:
        probs.append("候选规格的 frontmatter 不完整")
    else:
        if G.frontmatter_head(bf) != G.frontmatter_head(cf):
            probs.append("frontmatter 里 permissions 之外的字段被改动")
        probs += G.permission_guard(G.parse_permissions(bf), G.parse_permissions(cf))
    if kind == "fix":
        lost = G.param_lines(base) - G.param_lines(cand)
        if lost:
            probs.append(f"参数基线行被改动或删除 {sum(lost.values())} 行")
        if G.section_changed(base, cand, G.PARAMS_HEADING):
            probs.append("「五、策略参数基线」一节被改动——调参数只能走影子关")
    return probs


def diff_counts(base, cand):
    a = (G.split_frontmatter(base)[1] if base else "").split("\n")
    b = G.split_frontmatter(cand)[1].split("\n")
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
    prec = G.record_by_version(reg, parent)
    arch = G.source_path(prec) if prec else None
    if not arch:
        return None, f"父版本 v{parent} 没有不可变存档，无法复任"
    old = dict(version=act["version"], parent=parent, status=old_status, gate="rollback", trigger=trigger,
               deployed_at=act.get("deployed_at"), retired_at=G.today(), note=f"{GATE_LABEL[trigger]}：{reason}")
    old.update(archive_fields(G.source_path(act)))
    old.update(old_extra or {})
    G.append_record(reg, **old)
    G.append_record(reg, version=parent, parent=prec.get("parent"), status="active", gate="rollback", trigger=trigger,
                    replaces=act["version"], note=f"{GATE_LABEL[trigger]}：{reason}", **archive_fields(arch))
    G.save_registry(reg)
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
                "text": f"【RSI】三道关：候选 {shadow['candidate']['version']} 转正，接替现役。"
                        f"北极星 {ns['candidate']:.2f} 对 {ns['incumbent']:.2f}，入场率 {c['entry_rate']:.2f} 对 {i['entry_rate']:.2f}，"
                        f"胜率 {c['win_rate']:.2f} 对 {i['win_rate']:.2f}，对照 {shadow['days']} 个交易日。"}
    return {"type": "eliminate", "version": shadow["candidate"]["version"],
            "text": f"【RSI】三道关：候选 {shadow['candidate']['version']} 淘汰——{shadow['reason']}。"
                    f"对照 {shadow['days']} 个交易日，候选入场 {c['entered']} 笔。"}


# ---------- 影子工作区 ----------
def sync_shadow(home, spec_src=None, snapshot=False):
    """同步影子工作区。规格 = 候选存档；脚本与参照物 = 主仓库副本；
    台账、指标、日报只在启用时取一次主仓库快照（此后影子自己记账）。"""
    os.makedirs(os.path.join(home, ".opencode", "agents"), exist_ok=True)
    if spec_src:
        shutil.copyfile(spec_src, os.path.join(home, SHADOW_SPEC))
    for rel in SYNC_ITEMS:
        s, d = os.path.join(G.REPO, rel), os.path.join(home, rel)
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True, ignore=IGNORE)
        elif os.path.isfile(s):
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(s, d)
    for rel in ("glass/push", "glass/logs"):
        os.makedirs(os.path.join(home, rel), exist_ok=True)
    if snapshot:
        os.makedirs(os.path.join(home, "glass", "daily"), exist_ok=True)
        for name in os.listdir(G.DAILY_DIR):
            if name.endswith(".md"):
                d = os.path.join(home, "glass", "daily", name)
                if not os.path.exists(d):
                    shutil.copy2(os.path.join(G.DAILY_DIR, name), d)
        for rel in ("glass/journal.md", "glass/performance.json"):
            s = os.path.join(G.REPO, rel)
            if os.path.exists(s):
                shutil.copy2(s, os.path.join(home, rel))


def main_target_day(rows):
    return max((G.row_date(r) for r in rows), default=None)


def default_since(rows):
    """对照起算日 = 主台账最大目标日的下一天（自然日）"""
    top = main_target_day(rows)
    return (dt.date.fromisoformat(top) + dt.timedelta(days=1)).isoformat() if top else G.today()


def iso_day(s):
    """日期统一写成 YYYY-MM-DD（台账行是 YYYYMM-DD，比较前各自归一）"""
    d = G.norm_day(s)
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def dequeue(item):
    """队列里的这一项出队。jsonl 每次读取都是新对象，必须按内容匹配，不能用 is"""
    G.write_jsonl(G.QUEUE_FILE, [q for q in G.read_jsonl(G.QUEUE_FILE) if q != item])


# ---------- 子命令 ----------
def cmd_status(args):
    c = G.compute()
    if args.json:
        emit(c)
        return 0
    o, d, s = c["overall"], c["duty"], c["shadow"]
    duty_note = d["reason"] or f"现役 {d['version']} 入场 {d['entries']} 笔，违规 {d['violations']} 笔"
    print(f"现役版本：{c['active_version']}    北极星：{G.north_star_exact(o):.2f} 点/交易日"
          f"（净 {o['net_points']:+g} 点 ÷ {o['trading_days']} 个交易日）")
    print(f"达标线：胜率 {o['win_rate']:.3f}（≥0.85）  入场率 {o['entry_rate']:.3f}（≥0.80）  违规 {o['violation_count']}（=0）")
    print(f"在岗关：{d['verdict']}  {duty_note}")
    if s:
        cs, ns = s["candidate_stats"], s["north_star"]
        print(f"影子关：候选 {s['candidate']['version']}（起算 {s['candidate']['since']}）→ {s['verdict']}；{s['reason']}")
        print(f"        北极星 候选 {ns['candidate']:.2f} 对 现役 {ns['incumbent']:.2f}；"
              f"候选入场 {cs['entered']}/{G.MIN_ENTRIES} 笔，对照 {s['days']}/{G.MIN_DAYS} 个交易日")
    else:
        print("影子关：没有在测候选")
    q = G.read_jsonl(G.QUEUE_FILE)
    review = f"是（{c['review_trigger']}）" if c["review_required"] else "否"
    print(f"影子队列：{len(q)} 个候选    强制复盘：{review}")
    return 0


def cmd_verify(args):
    reg, act, _, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本")
    ver = "v%s" % act["version"]
    arch = G.source_path(act)
    if not arch:
        fail("现役版本没有不可变存档，无法核对", version=ver)
    want = G.sha256_file(arch)
    out = {"version": ver, "archive": G.rel_path(arch), "archive_sha256": want}
    if act.get("sha256") and act["sha256"] != want:
        fail("不可变存档与登记的哈希不一致，存档被改动，未做恢复", **out)
    cur = G.sha256_file(G.ACTIVE_FILE) if os.path.exists(G.ACTIVE_FILE) else None
    if cur == want:
        emit(dict({"ok": True, "repaired": False, "version": ver, "sha256": want}))
        return 0
    out["actual_sha256"] = cur
    if not args.repair:
        fail("现役规格文件与登记存档不一致", **out)
    kept = None
    if cur is not None:  # 留证：被改动过的文件存一份，便于追查是谁改的
        kept = os.path.join(G.FIX_DIR, "divergent", f"{G.today()}-{dt.datetime.now():%H%M%S}.md")
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copyfile(G.ACTIVE_FILE, kept)
        kept = G.rel_path(kept)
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
    st = G.load_state()
    if st.get("candidate"):
        fail(f"已有在测候选 v{st['candidate']['version']}，同时只测一个；先 shadow-drop")
    if not args.hypothesis.strip():
        fail("必须写明这个候选要检验的假设（--hypothesis）", 2)
    reg, act, rows, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本")
    arch_old = G.source_path(act)
    if not arch_old:  # 现役文件没有存档：以当前现役文件为准存一份
        arch_old = G.repo_path(archive_spec(G.ACTIVE_FILE, act["version"]))
    since = iso_day(args.since) if args.since else default_since(rows)
    cand = {"version": act["version"], "since": since, "started_at": now_iso(),
            "hypothesis": args.hypothesis.strip(), "file": G.rel_path(arch_old),
            "incumbent": "v%s" % act.get("parent"), "origin": "demote"}
    # 先建影子工作区（幂等、无副作用），再登记与改状态
    sync_shadow(home, arch_old, snapshot=True)
    event, err = restore_parent(reg, act, f"行为改动未经影子关即上线，退回影子对照（起算日 {since}）",
                                "demote", "shadow", {"since": since, "hypothesis": cand["hypothesis"]})
    if err:
        fail(err, version="v%s" % act["version"])
    st["candidate"] = cand
    G.save_state(st)
    emit({"ok": True, "candidate": cand, "events": [event]})
    return 0


def cmd_shadow_enqueue(args):
    src = inside_repo(args.file, "候选草稿")
    if not os.path.isfile(src):
        fail(f"候选草稿不存在：{args.file}", 2)
    if not args.hypothesis.strip():
        fail("必须写明可检验的改进想法（--hypothesis）", 2)
    text = G.read_text(src)
    probs = gate_problems(active_text(), text, "shadow")
    if probs:
        fail("候选不满足影子关的共同底线，未入队", problems=probs)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    st = G.load_state()
    if st.get("candidate") and st["candidate"].get("sha256") == digest:
        fail("同一份草稿已在影子对照中")
    queue = G.read_jsonl(G.QUEUE_FILE)
    if any(q.get("sha256") == digest for q in queue):
        fail("同一份草稿已在影子队列中")
    if len(queue) >= G.MAX_QUEUE:
        # 硬上限（2026-12-16 用户批准）：强制复盘一亮灯就每晚催一个新候选，队列只增不减，
        # 排在前面的永远轮不到。满员时先让队首测完，或用 shadow-drop 清掉不测的。
        fail(f"影子队列已满（{len(queue)}/{G.MAX_QUEUE} 个未测候选），未入队："
             "先让队首测完，或用 shadow-drop 清掉不打算测的候选", 2)
    os.makedirs(os.path.join(G.SHADOW_DIR, "drafts"), exist_ok=True)
    dst = os.path.join(G.SHADOW_DIR, "drafts", f"{G.today()}-{digest[:8]}-{os.path.basename(src)}")
    shutil.copyfile(src, dst)  # 入队即定格：之后原草稿再改不影响队列
    G.append_jsonl(G.QUEUE_FILE, {"enqueued_at": now_iso(), "file": G.rel_path(dst), "sha256": digest,
                                  "hypothesis": args.hypothesis.strip(), "from": G.rel_path(src)})
    emit({"ok": True, "queued": G.rel_path(dst), "queue_length": len(G.read_jsonl(G.QUEUE_FILE))})
    return 0


def cmd_shadow_start(args):
    st = G.load_state()
    if st.get("candidate"):
        emit({"ok": True, "started": False, "reason": f"已有在测候选 v{st['candidate']['version']}，同时只测一个"})
        return 0
    home = shadow_home()
    reg, act, rows, _ = active_rows()
    if act is None:
        fail("registry 里没有现役版本，无从对照")
    item, version, since = None, args.version, args.since
    if args.auto:
        queue = G.read_jsonl(G.QUEUE_FILE)
        if not queue:
            emit({"ok": True, "started": False, "reason": "影子队列为空"})
            return 0
        item = queue[0]
        src, hypothesis, since = G.repo_path(item["file"]), item["hypothesis"], item.get("since")
    else:
        if not args.file or not args.hypothesis:
            fail("需要 --auto，或同时给出 --file 与 --hypothesis", 2)
        src, hypothesis = inside_repo(args.file, "候选规格"), args.hypothesis
    cand_text = G.read_text(src)

    def rejected(why):
        """启用前被确定性规则拒绝：记入 history，队列里的这一项出队（否则会一直堵住后面的候选）"""
        st.setdefault("history", []).append({"file": G.rel_path(src), "outcome": "rejected_at_start",
                                             "at": now_iso(), "problems": why})
        G.save_state(st)
        if item is not None:
            dequeue(item)
        fail("候选未启用：" + "；".join(why), problems=why)

    probs = gate_problems(G.read_text(G.ACTIVE_FILE), cand_text, "shadow")
    if probs:
        rejected(["不满足影子关的共同底线——" + p for p in probs])
    if version == act["version"]:
        rejected([f"候选 v{version} 就是现役版本，无需对照"])
    since = iso_day(since) if since else default_since(rows)
    if not version:  # 版本号 = 登记簿最大版本号 + 1（不与在测候选撞号）；版本自述对齐后存为不可变存档
        version = max_version(reg) + 1
        stamped = stamp_version(cand_text, version) if G.self_version(cand_text) is not None else None
        if stamped is not None:
            tmp = os.path.join(G.SHADOW_DIR, "drafts", f"stamp-v{version}.md")
            G.write_text(tmp, stamped)
            src = G.repo_path(archive_spec(tmp, version))
            os.remove(tmp)
        else:
            src = G.repo_path(archive_spec(src, version))
    elif G.source_path(G.record_by_version(reg, version)):
        src = G.source_path(G.record_by_version(reg, version))  # 已有存档的版本号：一律用存档（如被退回影子的旧版本）
    else:
        src = G.repo_path(archive_spec(src, version))
    cand = {"version": version, "since": since, "started_at": now_iso(), "hypothesis": hypothesis.strip(),
            "file": G.rel_path(src), "sha256": G.sha256_file(src),
            "incumbent": "v%s" % act["version"], "origin": "queue" if args.auto else "manual"}
    sync_shadow(home, src, snapshot=True)
    G.append_record(reg, version=version, parent=act["version"], status="shadow", gate="shadow",
                    since=since, note=f"进入影子对照（起算日 {since}）：{cand['hypothesis']}", **archive_fields(src))
    G.save_registry(reg)
    if item is not None:
        dequeue(item)
    st["candidate"] = cand
    G.save_state(st)
    emit({"ok": True, "started": True, "candidate": cand})
    return 0


def cmd_shadow_prepare(args):
    st = G.load_state()
    cand = st.get("candidate")
    out = {"ok": True, "candidate": None, "runnable": False}
    if not cand:
        emit(dict(out, reason="没有在测候选"))
        return 0
    home = shadow_home()
    sync_shadow(home, G.repo_path(cand["file"]))  # 规格每夜恢复为候选存档：候选在影子里也不许改自己
    shadow_rows = G.L.journal_parse(os.path.join(home, "glass", "journal.md"))
    days = sorted({G.row_date(r) for r in G.L.journal_parse(G.JOURNAL)})
    target = days[-1] if days else None
    # settle_through：影子台账今晚结算到哪一天 = 主台账最新目标日的前一个目标日（该日行情已收盘可得）
    out.update(candidate="v%s" % cand["version"], since=cand["since"], target_day=target,
               settle_through=days[-2] if len(days) > 1 else None)
    if target is None or target < G.norm_day(cand["since"]):
        out["reason"] = "主台账最新目标日早于对照起算日，今晚影子无事可做"
    elif any(G.row_date(r) == target for r in shadow_rows):
        out["reason"] = "该目标日影子台账已有研判行"
    else:
        out["runnable"] = True
    emit(out)
    return 0


def cmd_shadow_skip(args):
    day = G.norm_day(args.date)
    if not any(G.row_date(r) == day for r in G.L.journal_parse(G.JOURNAL)):
        fail(f"主台账没有目标日 {day} 的行，跳过记录必须对应一个真实的对照日")
    G.append_jsonl(G.SKIPS_FILE, {"date": day, "reason": args.reason, "at": now_iso()})
    emit({"ok": True, "skipped": day})
    return 0


def cmd_shadow_drop(args):
    st = G.load_state()
    cand = st.get("candidate")
    if not cand:
        fail("没有在测候选")
    if args.version is not None and args.version != "current" and args.version != str(cand["version"]):
        fail(f"在测候选是 v{cand['version']}，不是 v{args.version}")
    reg = G.load_registry()
    src = G.repo_path(cand["file"])
    G.append_record(reg, version=cand["version"], parent=int(cand["incumbent"][1:]) if cand.get("incumbent") else None,
                    status="retired", gate="shadow", note=f"影子对照中途放弃：{args.reason}",
                    **archive_fields(src if os.path.exists(src) else None))
    G.save_registry(reg)
    finish_candidate(st, "dropped", {"reason": args.reason})
    G.save_state(st)
    emit({"ok": True, "dropped": "v%s" % cand["version"]})
    return 0


def cmd_fix_apply(args):
    """修复关：①故障记录属实且在有效期内 ②冻结段逐字不变 ③frontmatter 除 permissions 外逐字不变
    ④权限只紧不松 ⑤参数基线逐字保留 ⑥只替换规格文件这一个文件 ⑦通过即上线并存档登记"""
    req_path = os.path.abspath(args.request)
    if not req_path.startswith(os.path.join(G.FIX_DIR, "requests") + os.sep):
        fail("修复申请单须放在 genesis/fix/requests/ 之下", 2)
    req = G.load_json(req_path, None)
    if not isinstance(req, dict):
        fail("修复申请单不是合法的 JSON 对象", 2)
    reg, act, rows, _ = active_rows()
    result = {"request": G.rel_path(req_path), "at": now_iso(), "checks": {}, "applied": False}
    checks = result["checks"]

    def reject(reason):
        result["reason"] = reason
        os.makedirs(os.path.join(G.FIX_DIR, "results"), exist_ok=True)
        out = os.path.join(G.FIX_DIR, "results", os.path.splitext(os.path.basename(req_path))[0] + ".result.json")
        G.write_text(out, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        fail("修复关未通过：" + reason, **result)

    ftype, day = req.get("fault_type"), req.get("date")
    checks["fault_type"] = ftype in G.FAULT_TYPES
    checks["date"] = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day)))
    if not checks["fault_type"] or not checks["date"]:
        reject(f"故障类型须为 {G.FAULT_TYPES}，日期须为 YYYY-MM-DD")
    if req.get("agent", G.AGENT_ID) != G.AGENT_ID:
        reject("修复关只管辖 " + G.AGENT_ID)
    age = (dt.date.fromisoformat(G.today()) - dt.date.fromisoformat(day)).days
    checks["fresh"] = -G.FAULT_AHEAD_DAYS <= age <= G.FAULT_FRESH_DAYS
    if not checks["fresh"]:
        reject(f"故障记录不在最近 {G.FAULT_FRESH_DAYS} 天内（{day}）——旧故障不能当作改行为的依据")
    if ftype == "permission_denied":
        ev = G.evidence_permission_denied(day)
    elif ftype == "format_error":
        ev = G.evidence_format_error(day)
    else:
        found = (G.evidence_data_missing if ftype == "data_missing" else G.evidence_violation)(rows)["dates"]
        ev = {"verified": G.norm_day(day) in found, "count": sum(1 for d in found if d == G.norm_day(day)),
              "reason": "主台账没有该目标日的这类故障行"}
    checks["evidence"] = bool(ev.get("verified"))
    result["evidence"] = {k: ev[k] for k in ("count", "hits", "errors", "reason") if k in ev}
    if not checks["evidence"]:
        reject(f"{G.FAULT_NAMES[ftype]}：{day} 没有脚本可核实的故障记录")
    if act is None:
        reject("registry 里没有现役版本")
    cand_abs = os.path.abspath(str(req.get("candidate", "")))
    if not cand_abs.startswith(G.REPO + os.sep):
        reject(f"候选规格必须位于仓库内：{req.get('candidate')}")
    if os.path.normpath(cand_abs) == os.path.normpath(G.ACTIVE_FILE):
        reject("候选规格不能直接指向现役规格文件（改动请写成草稿）")
    if not os.path.isfile(cand_abs):
        reject(f"候选规格不存在：{req.get('candidate')}")
    cand_path = cand_abs
    base, cand = G.read_text(G.ACTIVE_FILE), G.read_text(cand_path)
    probs = gate_problems(base, cand, "fix")
    for name, bad in (("frozen", any("冻结段" in p for p in probs)),
                      ("frontmatter", any("frontmatter" in p for p in probs)),
                      ("permissions", any("放行" in p or "拒绝规则" in p for p in probs)),
                      ("params", any("参数基线" in p for p in probs))):
        checks[name] = not bad
    checks["single_file"] = True  # 本命令只写规格文件这一个文件（申请单里写别的路径也不会被执行）
    if probs:
        result["problems"] = probs
        reject("；".join(probs))
    if not (req.get("change") or "").strip():
        reject("必须写明改了什么（change）")
    version = max_version(reg) + 1
    text = stamp_version(cand, version)
    arch = archive_spec(cand_path, version)
    if text != cand:  # 版本自述与分配的版本号对齐后重写存档
        G.write_text(G.repo_path(arch), text)
    arch_abs = G.repo_path(arch)
    install_spec(arch_abs)
    note = (f"修复关上线：{G.FAULT_NAMES[ftype]}（{day}）。{req['change'].strip()}"
            f"【申请单 {G.rel_path(req_path)}】")
    G.append_record(reg, version=version, parent=act["version"], status="active", gate="fix",
                    fault_type=ftype, fault_date=day, note=note, **archive_fields(arch_abs))
    G.save_registry(reg)
    result.update(applied=True, version="v%s" % version, archive=arch)
    os.makedirs(os.path.join(G.FIX_DIR, "results"), exist_ok=True)
    G.write_text(os.path.join(G.FIX_DIR, "results", os.path.splitext(os.path.basename(req_path))[0] + ".result.json"),
                 json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    emit(result)
    return 0


def cmd_judge(args):
    """在岗关（现役违规、或满 20 笔后最近 20 笔合计亏损 → 回滚）+ 影子关（转正 / 淘汰 / 继续观察）"""
    reg, act, rows, vrows = active_rows()
    st = G.load_state()
    home, cand = shadow_home(need=False), st.get("candidate")
    shadow_rows, fmt_errs = [], 0
    if cand and home:  # 镜像影子台账进证据目录（随当晚归档提交）
        jp = os.path.join(home, "glass", "journal.md")
        if os.path.exists(jp):
            lines = G.read_text(jp).replace("\r\n", "\n").split("\n")
            since = G.norm_day(cand["since"])
            fmt_errs = sum(1 for e in G.lint_journal_lines(lines) if G.norm_day(e["date"]) >= since)
            shadow_rows = G.L.journal_parse(jp)
            os.makedirs(G.SHADOW_DIR, exist_ok=True)
            shutil.copy2(jp, os.path.join(G.SHADOW_DIR, "journal.md"))
            pp = os.path.join(home, "glass", "performance.json")
            if os.path.exists(pp):
                shutil.copy2(pp, os.path.join(G.SHADOW_DIR, "performance.json"))
    else:
        shadow_rows = G.L.journal_parse(G.shadow_journal_path())
    events = []
    duty = G.duty_verdict(vrows, act)
    if duty["verdict"] == "rollback":
        event, err = restore_parent(reg, act, duty["reason"], "duty", "retired")
        if err:
            duty.update(verdict="alert", reason=f"{duty['reason']}；但{err}")
            events.append({"type": "alert", "text": f"【RSI】三道关：{duty['reason']}，但无法回滚——{err}。"})
        else:
            events.append({"type": "rollback", "text": f"【RSI】三道关：现役 {event['from']} 已自动回滚到 {event['to']}——{event['reason']}。"})
    elif duty["verdict"] == "alert":
        events.append({"type": "alert", "text": f"【RSI】三道关：{duty['reason']}。"})
    shadow = G.shadow_verdict(rows, st, shadow_rows, fmt_errs)
    if shadow:
        if shadow["candidate"]["version"] == duty.get("version") and duty["verdict"] != "rollback":
            shadow.update(verdict="eliminate", reason="候选已是现役版本，无需对照")
        if shadow["verdict"] == "promote":
            src = G.repo_path(shadow["candidate"]["file"])
            old = G.active_record(reg)
            if old:
                G.append_record(reg, version=old["version"], parent=old.get("parent"), status="retired", gate="shadow",
                                deployed_at=old.get("deployed_at"), retired_at=G.today(),
                                note=f"被 v{shadow['candidate']['version']} 转正替代", **archive_fields(G.source_path(old)))
            G.append_record(reg, version=st["candidate"]["version"], parent=old["version"] if old else None, status="active",
                            gate="shadow", note=f"影子关转正（对照 {shadow['days']} 个交易日）：{shadow['reason']}。"
                                                f"假设：{st['candidate'].get('hypothesis', '')}", **archive_fields(src))
            G.save_registry(reg)
            install_spec(src)
            finish_candidate(st, "promoted", shadow)
            events.append(candidate_event("promote", shadow))
        elif shadow["verdict"] == "eliminate":
            c = st["candidate"]
            G.append_record(reg, version=c["version"], status="retired", gate="shadow",
                            parent=int(c["incumbent"][1:]) if c.get("incumbent") else None,
                            note=f"影子关淘汰（对照 {shadow['days']} 个交易日）：{shadow['reason']}",
                            **archive_fields(G.repo_path(c["file"]) if os.path.exists(G.repo_path(c["file"])) else None))
            G.save_registry(reg)
            finish_candidate(st, "eliminated", shadow)
            events.append(candidate_event("eliminate", shadow))
        G.save_state(st)
    G.append_jsonl(G.VERDICTS_FILE, {"at": now_iso(), "duty": duty, "shadow": shadow,
                                     "events": [{k: v for k, v in e.items() if k != "text"} for e in events]})
    emit({"ok": True, "duty": duty, "shadow": shadow, "events": events})
    return 0


def cmd_diff(args):
    cand_path = inside_repo(args.candidate, "候选规格")
    base, cand = active_text(), G.read_text(cand_path)
    bf, _ = G.split_frontmatter(base or "")
    cf, _ = G.split_frontmatter(cand or "")
    lost = G.param_lines(base or "") - G.param_lines(cand or "")
    fix, shadow = gate_problems(base, cand, "fix"), gate_problems(base, cand, "shadow")
    emit({"ok": True, "base_version": G.self_version(base or ""), "candidate": G.rel_path(cand_path),
         "candidate_version": G.self_version(cand), "frozen_changed": G.frozen_changed(base or "", cand or ""),
         "frontmatter_head_changed": (bf is None or cf is None or G.frontmatter_head(bf) != G.frontmatter_head(cf)),
         "permission_problems": G.permission_guard(G.parse_permissions(bf or ""), G.parse_permissions(cf or "")),
         "params_section_changed": G.section_changed(base or "", cand or "", G.PARAMS_HEADING),
         "param_lines_missing": list(lost.elements()),
         "diff": diff_counts(base or "", cand or ""),
         "fix_gate": {"ok": not fix, "problems": fix},
         "shadow_gate": {"ok": not shadow, "problems": shadow}})
    return 0


def cmd_lint(args):
    errs = G.working_lint()
    emit({"ok": not errs, "errors": errs})
    return 0 if not errs else 1


def cmd_fingerprint(args):
    """主仓库内容指纹：逐文件哈希后汇总。--save 存明细，--compare 与存的明细比对给出改动清单"""
    digests = {}
    for rel in ("glass", ".opencode", "genesis", "README.md", "agent-self-evolution.md"):
        p = os.path.join(G.REPO, rel)
        files = [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs]
        for f in files:
            # __pycache__ 是运行缓存；glass/data-cache 是已被 git 忽略的行情缓存（主仓库自己的脚本会写它）。
            # 二者都不会进归档，不参与「影子会话有没有改动主仓库」的比对。
            if "__pycache__" in f or f.endswith(".pyc") or os.sep + "data-cache" + os.sep in f:
                continue
            with open(f, "rb") as fh:
                digests[G.rel_path(f)] = hashlib.sha256(fh.read()).hexdigest()
    out = {"ok": True, "files": len(digests),
           "digest": hashlib.sha256(json.dumps(digests, sort_keys=True).encode()).hexdigest()[:16]}
    if args.save:
        G.write_text(args.save, json.dumps(digests))
    if args.compare:
        old = G.load_json(args.compare, {})
        out.update(changed=sorted(k for k in digests if k in old and old[k] != digests[k]),
                   added=sorted(k for k in digests if k not in old),
                   removed=sorted(k for k in old if k not in digests))
        out["ok"] = not (out["changed"] or out["added"] or out["removed"])
    emit(out)
    return 0 if out["ok"] else 1


def main():
    ap = argparse.ArgumentParser(description="创世三道关的执行入口")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("status")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("judge")
    p.set_defaults(fn=cmd_judge)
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
    p = sub.add_parser("fix-apply")
    p.add_argument("--request", required=True)
    p.set_defaults(fn=cmd_fix_apply)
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
