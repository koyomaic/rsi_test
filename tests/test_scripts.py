#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""确定性脚本层回归测试（纯本地：不联网，不写仓库内任何文件；台账样本一律用临时目录里的副本或合成行）

用法（仓库根目录）：
  python3 -B -m unittest discover -s tests -v

覆盖：
  · 台账解析（玻璃、豆粕各测一遍）：备注含竖线时整段保留；不含竖线的行与旧规则逐格一致
  · 结算落盘（玻璃、豆粕各测一遍）：结算整行重写后，原备注（含竖线）完整保留并追加结算说明；其余行逐字不变
  · 三道关的台账解析与格式校验：与 lib_glass 同一规则；列数不足仍报错，备注含竖线不报错
  · 北极星：补充口径（现役单独 / 成本敏感）不改动任何既有字段；成本为 0 时与北极星逐值相等；
    豆粕的成本口径只在显式给成本时多一行，默认输出逐字不变
  · 影子关 / 在岗关：把现行判定规则钉住——规则要变必须连测试一起改（改规则须经用户批准）
  · 只读诊断（不参与三道关）：因子评分面板的合成与逐因子去掉后的方向；最简平衡表的独立性地图、
    恒等式复算（周键按 ISO 周对齐、不是 ISO 周的键跳过）、数字只按字面解析、真实快照只读运行
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
import datetime as dt
from unittest import mock

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(ROOT, "glass", "scripts"), os.path.join(ROOT, "meal", "scripts"),
           os.path.join(ROOT, "genesis", "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import lib_glass as GLASS  # noqa: E402
import lib_meal as MEAL  # noqa: E402
import north_star as NS  # noqa: E402

G = NS.G
DATE_ROW = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|")
HEADER = ("| 目标交易日 | 合约 | 方向 | 触发价 | 止损价 | 目标价 | 信号来源日报 | 规格版本 | 状态 | 入场价 | "
          "离场类型 | 离场价 | 盈亏(点) | 违规 | 备注 |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
NOTE_WITH_PIPES = "【研判B】幂等护栏：台账原无12-18行 | 行情取自甲源 | 乙源作交叉核对"


def load(name, rel):
    """按路径加载模块（glass 与 meal 各有一个 settle_ledger.py，不能靠模块名导入）"""
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def legacy_cells(line):
    """2026-12-18 之前的台账解析规则：按竖线全切、取前 15 格（备注在第一个竖线处截断）"""
    return [c.strip() for c in line.strip().strip("|").split("|")][:15]


class Domain:
    """一个领域的台账约定：共享库、结算脚本、合成行用的合约与价位、结算时要替换掉的取数函数"""

    def __init__(self, lib, settle, contract, tsg, bar, feeds):
        self.lib, self.settle, self.contract, self.tsg, self.bar, self.feeds = lib, settle, contract, tsg, bar, feeds

    def row(self, note, status="待结算", entry="—", exit_type="—", exit="—", pnl="—"):
        return (f"| 2026-12-18 | {self.contract} | 多 | {self.tsg[0]} | {self.tsg[1]} | {self.tsg[2]} | "
                f"daily/20261218.md | v7 | {status} | {entry} | {exit_type} | {exit} | {pnl} | 否 | {note} |\n")


DOMAINS = {
    "glass": Domain(
        GLASS, load("settle_ledger_glass_under_test", "glass/scripts/settle_ledger.py"), "FG2703", (878, 858, 886),
        {"open": 880.0, "high": 890.0, "low": 870.0, "close": 885.0},
        {"czce_fetch": ("行情表", True, "测试源"), "czce_one": {"open": 880.0, "high": 890.0, "low": 870.0, "close": 885.0}}),
    "meal": Domain(
        MEAL, load("settle_ledger_meal_under_test", "meal/scripts/settle_ledger.py"), "M2705", (2853, 2810, 2876),
        {"open": 2855.0, "high": 2880.0, "low": 2840.0, "close": 2870.0},
        {"bar_for": ({"open": 2855.0, "high": 2880.0, "low": 2840.0, "close": 2870.0}, "测试源"),
         "sunsirs_crosscheck": None}),
}
# 合成行情下的结算结果（开盘价高于触发价 → 开盘入场；最高价覆盖目标价 → 目标离场）
EXPECTED = {"glass": ("880", "886", "+6"), "meal": ("2855", "2876", "+21")}


class JournalParseCases:
    """台账解析（玻璃、豆粕共用同一组用例）"""

    def test_plain_row_matches_legacy_rule(self):
        line = self.DOMAIN.row("普通备注，没有竖线")
        cells = self.DOMAIN.lib.journal_cells(line)
        self.assertEqual(cells, legacy_cells(line))
        self.assertEqual(len(cells), 15)

    def test_note_with_pipes_is_kept_whole(self):
        line = self.DOMAIN.row(NOTE_WITH_PIPES)
        cells = self.DOMAIN.lib.journal_cells(line)
        self.assertEqual(len(cells), 15)
        self.assertEqual(cells[14], NOTE_WITH_PIPES)
        self.assertEqual(cells[:14], legacy_cells(line)[:14])  # 前 14 列不受影响
        # 旧规则确实把备注截在第一个竖线处——本用例锁住的正是这个缺陷
        self.assertEqual(legacy_cells(line)[14], NOTE_WITH_PIPES.split(" | ")[0])

    def test_short_row_is_rejected(self):
        self.assertEqual(self.DOMAIN.lib.journal_cells("| 2026-12-18 | FG2703 | 多 |\n"), [])

    def test_rebuilt_line_parses_back_to_same_cells(self):
        cells = self.DOMAIN.lib.journal_cells(self.DOMAIN.row("甲 | 乙"))
        self.assertEqual(self.DOMAIN.lib.journal_cells(self.DOMAIN.lib.journal_row_line(cells)), cells)


class JournalParseGlass(JournalParseCases, unittest.TestCase):
    DOMAIN = DOMAINS["glass"]


class JournalParseMeal(JournalParseCases, unittest.TestCase):
    DOMAIN = DOMAINS["meal"]


class SettleRewriteCases:
    """结算落盘：整行重写不得丢备注（玻璃、豆粕共用同一组用例）"""

    def test_settlement_keeps_note_with_pipes(self):
        d = self.DOMAIN
        settled = d.row("已结算行的备注 | 里面也有竖线", status="已入场", entry="871", exit_type="目标", exit="878", pnl="+7")
        original = HEADER + settled + d.row(NOTE_WITH_PIPES)
        with tempfile.TemporaryDirectory() as tmp:
            journal, perf = os.path.join(tmp, "journal.md"), os.path.join(tmp, "performance.json")
            with open(journal, "w", encoding="utf-8") as fh:
                fh.write(original)
            argv = ["settle_ledger.py", "--date", "20261218", "--journal", journal, "--perf", perf]
            with contextlib.ExitStack() as stack:
                for name, value in d.feeds.items():  # 取数一律换成合成行情：不联网、不读缓存
                    stack.enter_context(mock.patch.object(d.lib, name, new=lambda *_, v=value: v))
                stack.enter_context(mock.patch.object(sys, "argv", argv))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(warnings.catch_warnings())
                warnings.simplefilter("ignore", ResourceWarning)
                self.assertEqual(d.settle.main(), 0)
            with open(journal, encoding="utf-8") as fh:
                after = fh.read().splitlines()
            self.assertEqual(after[:3], original.splitlines()[:3])  # 表头两行与已结算行逐字不变
            cells = d.lib.journal_cells(after[3])
            self.assertEqual((cells[9], cells[11], cells[12]), EXPECTED[self.NAME])
            self.assertTrue(cells[14].startswith(NOTE_WITH_PIPES + " 【结算A "), cells[14][:300])
            self.assertEqual(len(d.lib.journal_parse(journal)), 2)
            with open(perf, encoding="utf-8") as fh:
                perf_obj = json.load(fh)
            self.assertEqual((perf_obj["entered"], perf_obj["wins"], perf_obj["net_points"]),
                             (2, 2, 7 + float(EXPECTED[self.NAME][2])))


class SettleRewriteGlass(SettleRewriteCases, unittest.TestCase):
    DOMAIN, NAME = DOMAINS["glass"], "glass"


class SettleRewriteMeal(SettleRewriteCases, unittest.TestCase):
    DOMAIN, NAME = DOMAINS["meal"], "meal"


class RealJournalUnchanged(unittest.TestCase):
    """真实台账：新规则的前 14 列与旧规则逐格一致，备注只可能更长（只可能找回被截掉的部分）"""

    def check(self, rel, lib):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            self.skipTest("没有台账：" + rel)
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        old = [legacy_cells(ln) for ln in lines if DATE_ROW.match(ln)]
        new = lib.journal_parse(path)
        self.assertEqual(len(new), len(old))
        for r, old_cells in zip(new, old):
            self.assertEqual(r["cells"][:14], old_cells[:14], r["cells"][0])
            self.assertTrue(r["cells"][14].startswith(old_cells[14]), r["cells"][0])

    def test_glass_journal(self):
        self.check("glass/journal.md", GLASS)

    def test_meal_journal(self):
        self.check("meal/journal.md", MEAL)


class GateJournalParsing(unittest.TestCase):
    """三道关自己那份台账解析与格式校验：规则只认 lib_glass.journal_cells 一处"""

    def test_gate_parse_equals_lib_parse_on_real_journal(self):
        with open(G.JOURNAL, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        gate = [(r["idx"], r["cells"]) for r in G.parse_journal_lines(lines)]
        lib = [(r["idx"], r["cells"]) for r in GLASS.journal_parse(G.JOURNAL)]
        self.assertEqual(gate, lib)

    def test_lint_accepts_pipes_in_note_and_rejects_short_row(self):
        good = DOMAINS["glass"].row(NOTE_WITH_PIPES).rstrip("\n")
        self.assertEqual(G.lint_journal_lines([good]), [])
        short = "| 2026-12-18 | FG2703 | 多 | 878 | 858 | 886 | daily/x.md | v7 | 待结算 |"
        errs = G.lint_journal_lines([short])
        self.assertEqual(len(errs), 1)
        self.assertIn("列数不足 15", errs[0]["error"])

    def test_real_artifacts_pass_lint(self):
        with open(G.JOURNAL, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        with open(G.PERF, encoding="utf-8") as fh:
            perf = json.load(fh)
        self.assertEqual(G.lint_artifacts(lines, perf, G.latest_report_text()), [])


class NorthStarSupplement(unittest.TestCase):
    """补充口径只做加法：既有字段一个不动，成本为 0 时与北极星逐值相等"""

    def test_cost_view_math(self):
        view = NS.cost_view({"entered": 2, "trading_days": 4, "net_points": 10.0}, 1.0)
        self.assertEqual((view["net_after_cost"], view["per_trading_day"], view["breakeven_cost"]), (8.0, 2.0, 5.0))

    def test_zero_cost_equals_north_star(self):
        st = {"entered": 3, "trading_days": 6, "net_points": -13.0}
        self.assertEqual(NS.cost_view(st, 0.0)["per_trading_day"], round(st["net_points"] / 6, 2))

    def test_no_entries(self):
        view = NS.cost_view({"entered": 0, "trading_days": 3, "net_points": 0.0}, 1.0)
        self.assertIsNone(view["breakeven_cost"])
        self.assertEqual(view["per_trading_day"], 0.0)

    def test_supplement_leaves_official_fields_untouched(self):
        res = G.compute("2026-12-18")
        before = {k: json.dumps(v, sort_keys=True, ensure_ascii=False) for k, v in res.items()}
        out = NS.supplement(res, 2.0)
        self.assertEqual(set(out) - set(before), {"supplementary"})
        for key, text in before.items():
            self.assertEqual(json.dumps(out[key], sort_keys=True, ensure_ascii=False), text, key)
        sup = out["supplementary"]
        self.assertEqual(sup["active"]["version"], res["active_version"])
        self.assertEqual(sup["active"]["stats"], res["by_version"].get(res["active_version"]))
        o = res["overall"]
        self.assertEqual(sup["cost"]["overall"]["net_after_cost"], round(o["net_points"] - 2.0 * o["entered"], 2))

    def test_summary_lines(self):
        res = G.compute("2026-12-18")
        text = NS.summary(NS.supplement(res))
        self.assertIn("成本口径（补充，不参与三道关）", text)
        if res["by_version"].get(res["active_version"]):
            self.assertIn("现役单独口径 " + res["active_version"], text)

    def test_cli_runs(self):
        for extra in ([], ["--json"], ["--cost-points", "2"]):
            run = subprocess.run([sys.executable, "-B", "genesis/scripts/north_star.py", *extra],
                                 cwd=ROOT, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            if "--json" in extra:
                self.assertIn("supplementary", json.loads(run.stdout))


def gate_row(date, pnl=None, ver="v7"):
    """影子关 / 在岗关用的合成台账行：pnl 为数字 → 已入场；None → 观望"""
    if pnl is None:
        cells = [date, "FG2703", "观望", "—", "—", "—", "daily/x.md", ver, "观望", "—", "—", "—", "—", "否", "备注"]
    else:
        cells = [date, "FG2703", "多", "878", "858", "886", "daily/x.md", ver, "已入场", "880", "目标", "886",
                 "%+g" % pnl, "否", "备注"]
    line = GLASS.journal_row_line(cells)
    return {"idx": 0, "cells": GLASS.journal_cells(line), "line": line}


def series(days, entered, pnl, ver="v7"):
    """entered 天入场（每笔 pnl 点），其余观望；日期用 2099 年，避开真实台账与跳过记录"""
    return [gate_row("2099-01-%02d" % (i + 1), pnl if i < entered else None, ver) for i in range(days)]


NSM = load("north_star_meal_under_test", "meal/scripts/north_star_meal.py")


class MealNorthStarCost(unittest.TestCase):
    """豆粕北极星的成本口径：默认输出逐字不变（meal-researcher.md 要求照抄）；给了成本才另加一行；公式与玻璃一致"""

    def journal(self, tmp):
        d = DOMAINS["meal"]
        path = os.path.join(tmp, "journal.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(HEADER + d.row("已结算", status="已入场", entry="2855", exit_type="目标", exit="2876", pnl="+21")
                     + d.row("待结算"))  # 待结算日也计入分母：2 个交易日、1 笔入场、净 +21 点
        return path

    def test_cost_reading_is_supplementary_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, cost = NSM.compute(self.journal(tmp)), NSM.compute(self.journal(tmp), 2.0)
        for key in ("overall", "targets", "duty", "review_required", "review_trigger"):
            self.assertEqual(cost[key], base[key])  # 既有字段原样不动
        self.assertEqual(base["supplementary"]["cost"]["overall"],
                         {"cost_points": 0.0, "entered": 1, "net_after_cost": 21.0, "per_trading_day": 10.5,
                          "breakeven_cost": 21.0})  # 成本为 0 时与北极星逐值相等
        self.assertEqual(cost["supplementary"]["cost"]["overall"],
                         {"cost_points": 2.0, "entered": 1, "net_after_cost": 19.0, "per_trading_day": 9.5,
                          "breakeven_cost": 21.0})
        text = NSM.summary(cost).splitlines()
        self.assertTrue(text[2].startswith("成本口径（补充，不参与判定）每笔入场平均 +21 点"))
        self.assertIn("北极星 +9.50 点/交易日（净 +19 点 ÷ 2 个交易日）", text[2])
        self.assertEqual("\n".join(text[:2] + text[3:]), NSM.summary(base))  # 去掉成本行即默认输出


class GateVerdictRules(unittest.TestCase):
    """影子关 / 在岗关的现行判定规则（特征测试：结论变了测试必须跟着变，而改规则须经用户批准）"""

    CAND = {"candidate": {"version": 8, "since": "2099-01-01", "started_at": "2099-01-01T00:00:00",
                          "hypothesis": "测试", "file": "x.md"}}
    INCUMBENT = {"version": 7, "parent": 6}

    def test_promote_when_sample_ok_and_profit_higher(self):
        main, shadow = series(30, 20, 1), series(30, 20, 2, "v8")
        out = G.shadow_verdict(main, self.CAND, shadow)
        self.assertEqual((out["days"], out["sample_ok"]), (30, True))
        self.assertEqual(out["north_star"], {"candidate": 1.3333, "incumbent": 0.6667, "diff": 0.6667})
        self.assertEqual((out["verdict"], out["reason"]), ("promote", "北极星 1.33 对 0.67，高出 100%，胜率不低于现役"))

    def test_filter_candidate_promotes_on_profit_despite_lower_entry_rate(self):
        """用户裁定 2026-12-18：持续盈利是第一指标，盈利够就可以转——入场率不再是转正门槛。
        候选少出手但每笔更赚（北极星高出 20% 以上）→ 转正，理由里如实写明入场率低于现役"""
        main, shadow = series(30, 30, 0.5), series(30, 24, 1, "v8")
        out = G.shadow_verdict(main, self.CAND, shadow)
        self.assertEqual((out["candidate_stats"]["entry_rate"], out["incumbent_stats"]["entry_rate"]), (0.8, 1.0))
        self.assertEqual((out["candidate_stats"]["avg_pnl"], out["incumbent_stats"].get("avg_pnl")), (1.0, 0.5))
        self.assertEqual(out["verdict"], "promote")
        self.assertIn("入场率 0.80 低于现役 1.00", out["reason"])

    def test_lower_win_rate_still_blocks(self):
        """裁定放开的是入场率；胜率低于现役的候选仍不转正（留待用户另行裁定）"""
        shadow = series(30, 20, 3, "v8")
        for row in shadow[15:20]:
            row["cells"][GLASS.C_PNL] = "-1"
        out = G.shadow_verdict(series(30, 20, 1), self.CAND, shadow)
        self.assertEqual((out["north_star"]["candidate"], out["candidate_stats"]["win_rate"]), (1.3333, 0.75))
        self.assertEqual((out["verdict"], out["reason"]), ("observe", "继续观察"))

    def test_candidate_must_itself_be_profitable(self):
        """「盈利够」的前提是候选自己在赚钱：现役为负时，亏得比现役少不算盈利"""
        main = series(30, 15, -1)  # 现役北极星 -0.5
        out = G.shadow_verdict(main, self.CAND, series(30, 20, -0.1, "v8"))
        self.assertEqual((out["verdict"], out["reason"]), ("observe", "继续观察"))
        out = G.shadow_verdict(main, self.CAND, series(30, 20, 0.5, "v8"))
        self.assertEqual(out["verdict"], "promote")

    def test_insufficient_sample_is_observe(self):
        out = G.shadow_verdict(series(10, 5, 1), self.CAND, series(10, 5, 2, "v8"))
        self.assertEqual((out["verdict"], out["sample_ok"]), ("observe", False))
        self.assertIn("样本不足", out["reason"])

    def test_slow_candidate_that_cannot_reach_sample_is_eliminated_at_halfway(self):
        """入场率不再是门槛后，低入场率候选唯一的拦路石是样本。对照过半（30 日）时按当前节奏到期凑不够 20 笔、
        且比现役慢一半以上 → 拿不到转正所需的样本，提前淘汰，不白占影子位到第 60 日。
        哪怕候选北极星更高也一样：20 笔是转正所需的最少样本"""
        main = series(30, 18, 1)  # 现役 18 笔，北极星 0.60
        out = G.shadow_verdict(main, self.CAND, series(30, 4, 5, "v8"))  # 候选 4 笔 × +5，北极星 0.67
        self.assertGreater(out["north_star"]["candidate"], out["north_star"]["incumbent"])
        self.assertEqual(out["verdict"], "eliminate")
        self.assertEqual(out["reason"], "对照满 30 个交易日候选入场仅 4 笔（现役同期 18 笔），不到现役的一半；"
                                       "按此节奏到第 60 个交易日也凑不够 20 笔，拿不到转正所需的样本，按无法取证淘汰")

    def test_slow_candidate_is_kept_when_pace_is_enough_or_incumbent_is_also_slow(self):
        main = series(30, 18, 1)
        self.assertEqual(G.shadow_verdict(main, self.CAND, series(30, 10, 5, "v8"))["verdict"], "observe")  # 30 日 10 笔：按节奏正好凑够
        self.assertEqual(G.shadow_verdict(series(30, 6, 1), self.CAND, series(30, 4, 5, "v8"))["verdict"], "observe")  # 现役也慢：清淡行情不算候选的错
        partial = series(30, 4, 5, "v8")
        del partial[14]  # 候选缺一天研判行：缺行另有条款管，不按节奏淘汰
        self.assertEqual(G.shadow_verdict(main, self.CAND, partial)["verdict"], "observe")

    def test_violation_or_missing_rows_eliminate(self):
        shadow = series(30, 20, 2, "v8")
        shadow[3]["cells"][GLASS.C_VIOL] = "是"
        out = G.shadow_verdict(series(30, 20, 1), self.CAND, shadow)
        self.assertEqual(out["verdict"], "eliminate")
        self.assertIn("违规", out["reason"])
        out = G.shadow_verdict(series(30, 30, 1), self.CAND, series(27, 27, 1, "v8"))
        self.assertEqual(out["verdict"], "eliminate")
        self.assertIn("没有产出研判行", out["reason"])

    def test_duty_gate(self):
        ok = G.duty_verdict(series(10, 10, 1), self.INCUMBENT)
        self.assertEqual((ok["verdict"], ok["entries"], ok["last_window_sum"]), ("ok", 10, 10.0))
        losing = G.duty_verdict(series(20, 20, -1), self.INCUMBENT)
        self.assertEqual((losing["verdict"], losing["rollback_to"]), ("rollback", "v6"))
        self.assertIn("最近 20 笔", losing["reason"])
        few = G.duty_verdict(series(5, 5, -1), self.INCUMBENT)  # 不满 20 笔：亏损也不回滚（现行规则）
        self.assertEqual(few["verdict"], "ok")
        viol = series(3, 3, 1)
        viol[0]["cells"][GLASS.C_VIOL] = "是"
        self.assertEqual(G.duty_verdict(viol, self.INCUMBENT)["verdict"], "rollback")


def g5g6(daily_dir, out_file):
    run = subprocess.run(["node", "genesis/scripts/g5g6-metrics.js", out_file], cwd=ROOT,
                         env=dict(os.environ, G5G6_DAILY_DIR=daily_dir),
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr
    with open(out_file, encoding="utf-8") as fh:
        return json.load(fh)


class G5G6Metrics(unittest.TestCase):
    """G5/G6 前瞻指标脚本：真实样本里最早 6 对钉死（前瞻样本不许改判），解析规则用合成日报覆盖"""

    ALLOWED_REASONS = {"方向未解析", "基日K缺失", "目标日K缺失", "合约切换"}
    # (预测日, 目标日) -> (方向, 是否正确, 基日收盘, 目标日收盘, 区间覆盖率)，取自 2026-12-18 修复解析前的输出
    EARLY_SIX = {
        ("20261117", "20261118"): ("偏空", False, 883, 899, 0.4167),
        ("20261118", "20261119"): ("偏多", True, 899, 904, 0.4167),
        ("20261119", "20261120"): ("偏空", True, 904, 885, 0.4643),
        ("20261120", "20261123"): ("偏空", True, 885, 867, 0.4615),
        ("20261123", "20261124"): ("偏空", False, 867, 872, 1),
        ("20261124", "20261125"): ("偏空", False, 872, 877, 0.75),
    }
    K_TABLE = ("| 字段 | 数值 | 来源 |\n|---|---|---|\n| 昨结 | %(z)s | 同上 |\n| 开盘 | %(o)s | 同上 |\n"
               "| 最高 | %(h)s | 同上 |\n| 最低 | %(l)s | 同上 |\n| 收盘 | %(c)s | 同上 |\n")

    @classmethod
    def setUpClass(cls):
        if shutil.which("node") is None:
            raise unittest.SkipTest("需要 node")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = os.path.join(cls.tmp.name, "metrics.json")
        cls.res = g5g6(os.path.join(ROOT, "glass", "daily"), cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_one_pair_per_report_and_summary_consistent(self):
        res = self.res
        reports = sorted(f for f in os.listdir(os.path.join(ROOT, "glass", "daily")) if f.endswith(".md"))
        self.assertEqual([d["file"] for d in res["days"]], reports)
        self.assertEqual(res["warnings"], [])
        ok = [d for d in res["days"] if d.get("status") != "INCOMPLETE"]
        for d in ok:
            self.assertLess(d["pred_date"], d["target_date"], d["file"])
            for date in (d["pred_date"], d["target_date"]):  # 两端都必须是同一合约的日K
                self.assertIn(date + " " + d["contract"] + "←", res["price_sources"], d["file"])
        self.assertEqual(len({d["pred_date"] for d in ok}), len(ok))  # 同一个预测日不重复计分
        bad = [d for d in res["days"] if d.get("status") == "INCOMPLETE"]
        self.assertTrue(all(d["reason"] in self.ALLOWED_REASONS for d in bad), bad)
        s = res["summary"]
        self.assertEqual((s["incomplete"]["count"], sum(s["incomplete"]["reasons"].values())), (len(bad), len(bad)))
        self.assertEqual(s["g5"]["valid_days"], len(ok))
        self.assertLessEqual(s["g5"]["correct"], s["g5"]["non_neutral"])
        self.assertLessEqual(s["g5"]["non_neutral"], len(ok))
        self.assertEqual(s["baselines"]["n"], len(ok))

    def test_early_six_pairs_are_unchanged(self):
        got = {(d["pred_date"], d["target_date"]): d for d in self.res["days"]}
        for key, (direction, correct, base_close, target_close, coverage) in self.EARLY_SIX.items():
            d = got[key]
            self.assertEqual((d["direction"], d["g5"]["correct"], d["base_close"], d["target"]["c"], d["g6"]["coverage"]),
                             (direction, correct, base_close, target_close, coverage), key)

    def test_reports_named_by_target_date_and_roll_day(self):
        """真实日报：20261207.md 起按目标日命名；12-11 换月日那对跨合约，不得计入"""
        got = {d["file"]: d for d in self.res["days"]}
        self.assertEqual((got["20261217.md"]["pred_date"], got["20261217.md"]["target_date"]), ("20261216", "20261217"))
        roll = got["20261211.md"]
        self.assertEqual((roll["status"], roll["reason"], roll["base_contract"], roll["target_contract"]),
                         ("INCOMPLETE", "合约切换", "FG2701", "FG2703"))

    def test_parsing_rules_on_synthetic_reports(self):
        """合成日报覆盖四条规则：按目标日命名、字段表格 / 行内两种日K写法、只取主力合约、方向词带限定"""
        a = ("# 玻璃（FG）研判日报 2026-01-05（合约：FG2701，规格版本：v7）\n\n"
             "> 基日 D=2026-01-05（周一），目标交易日 D+1=2026-01-06（周二）。\n\n## 数据快照\n\n"
             "**FG2701 日K（2026-01-05 基日D）**：\n\n" + self.K_TABLE % dict(z=900, o=902, h=910, l=898, c=905) + "\n"
             "**FG2703 日K（2026-01-05，月差组件）**：\n\n" + self.K_TABLE % dict(z=890, o=891, h=892, l=880, c=882) + "\n"
             "## 明日研判\n\n- 预计核心运行区间 **895–915**\n- **技术方向：弱偏多（测试）**\n\n"
             "## 明日策略\n\n**方向：多（FG2701）**\n")
        b = ("# 玻璃（FG）研判日报 2026-01-07（合约：FG2703，规格版本：v7）\n\n"
             "> 基日 D=2026-01-06（已收盘），研判目标日 D+1=2026-01-07。\n\n## 数据快照\n\n"
             "FG2703 日K（2026-01-06，czce_daily.py 直取）：\n\n"
             "- 昨结 882 / 开 881 / 高 892 / 低 880 / 收 890 / 结 889\n\n"
             "## 明日研判\n\n- 核心波动区间：**870–880**\n- 方向：**偏空**。\n\n"
             "## 明日策略\n\n- **方向：观望（FG2703，一词理由：测试）**\n")
        c = ("# 玻璃（FG）研判日报 2026-01-08（合约：FG2703，规格版本：v7）\n\n"
             "> 基日 D=2026-01-07（周三），目标交易日 D+1=2026-01-08（周四）。\n\n## 数据快照\n\n"
             "**FG2703 日K（2026-01-07 基日D，主力）**：\n\n" + self.K_TABLE % dict(z=889, o=882, h=886, l=878, c=884) + "\n"
             "## 明日研判\n\n- S2 = **876–878**\n- R2 = **892–895**\n- **方向：临界偏多（测试）**\n\n"
             "## 明日策略\n\n- **方向：观望（FG2703）**\n")
        d = ("# 玻璃（FG）研判日报 2026-01-09（合约：FG2703，规格版本：v7）\n\n"
             "> 基日 D=2026-01-08（周四），目标交易日 D+1=2026-01-09（周五）。\n\n## 数据快照\n\n"
             "**FG2703 日K（2026-01-08 基日D，主力）**：\n\n" + self.K_TABLE % dict(z=885, o=885, h=890, l=883, c=889) + "\n"
             "## 明日研判\n\n- 核心运行区间：**880–887**\n- **技术方向：中性偏弱**\n\n"
             "## 明日策略\n\n- **方向：观望（FG2703）**\n")
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("20260105.md", a), ("20260107.md", b), ("20260108.md", c), ("20260109.md", d)):
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(text)
            out = os.path.join(self.tmp.name, "synthetic.json")
            res = g5g6(tmp, out)
        days = {d["file"]: d for d in res["days"]}
        self.assertEqual(res["warnings"], [])
        self.assertIn("20260105 FG2701←表K:20260105.md", res["price_sources"])  # 只取主力合约，月差组件的次主力不进主序列
        self.assertNotIn("20260105 FG2703", res["price_sources"])
        self.assertEqual((days["20260105.md"]["status"], days["20260105.md"]["reason"], days["20260105.md"]["direction"]),
                         ("INCOMPLETE", "合约切换", "偏多"))  # 弱偏多 归偏多
        b_day = days["20260107.md"]  # 文件按目标日命名：基日是 01-06，行内日K、加粗方向词
        self.assertEqual((b_day["pred_date"], b_day["target_date"], b_day["direction"], b_day["direction_raw"]),
                         ("20260106", "20260107", "偏空", "- 方向：**偏空**。"))
        self.assertEqual((b_day["base_close"], b_day["target"]["c"], b_day["g5"]["correct"]), (890, 884, True))
        self.assertEqual((b_day["range"], b_day["g6"]["coverage"], b_day["winkler_1d"]), ([870, 880], 0.25, 90))
        c_day = days["20260108.md"]
        self.assertEqual((c_day["pred_date"], c_day["direction"], c_day["g5"]["correct"]), ("20260107", "偏多", True))
        self.assertEqual((c_day["range_kind"], c_day["range"], c_day["g6"]["coverage"]), ("S2–R2 全幅", [876, 892], 1))
        self.assertEqual((days["20260109.md"]["status"], days["20260109.md"]["direction"]), ("INCOMPLETE", "中性"))  # 中性偏弱 归中性
        s = res["summary"]
        self.assertEqual((s["g5"]["valid_days"], s["g5"]["non_neutral"], s["g5"]["correct"]), (2, 2, 2))
        self.assertEqual((s["incomplete"]["count"], s["incomplete"]["reasons"]), (2, {"合约切换": 1, "目标日K缺失": 1}))


FS = load("factor_scores_under_test", "genesis/scripts/factor_scores.py")
PINNED_UNTIL = "20261218"  # 因子面板首批读数钉死的样本窗（目标日 ≤ 当日）；之后的日报只做结构校验


class FactorScoresPanel(unittest.TestCase):
    """因子评分面板（只读诊断，不参与三道关）：合成规则、去掉因子后的原因拆分、原始数值严格抽取、已核对的真实样本"""

    SCORE_HEADER = ("| 因子 | 数据 as_of | 核心观察 | 分数 | 权重 | 来源 | 新鲜度 | 评分理由 |\n"
                    "|---|---|---|---|---|---|---|---|\n")
    NEW_STYLE = (  # 新版式：合成块用 score_S / coverage_C；四级标题「合成结果」不是一节的终点，三级标题才是
        "# 玻璃（FG）研判日报（规格版本：v7）\n\n> 基日 D=2099-01-05（周一），目标交易日 D+1=2099-01-06。\n\n"
        "## 明日研判\n\n### 基本面因子评分表\n\n" + SCORE_HEADER +
        "| 库存 | 12-04（全国样本326.55） | 全国样本331.32(11-23)→330.69(11-23)→**326.55(12-04)**，去库停滞 | 0 | 30% | 站点 | fresh | 无趋势 |\n"
        "| 供给 | 11-27（日熔量13.94） | 日熔量14.03(11-12)→13.99(11-19)→13.94(11-27)连续三期下降 | **+1** | 25% | 站点 | fresh | 连降 |\n"
        "| 需求 | — | 未取得连续观测数据 | **null** | 25% | — | — | 无序列 |\n"
        "| 基差/月差 | 12-03 | 沙河基差走弱 | −1 | 20% | 站点 | fresh | 走弱 |\n\n"
        "**合成结果（判定用未舍入原值）**：\n\n```yaml\n"
        "score_S: −0.067          # 此处故意写错，面板须报「自报与重算不一致」\n"
        "coverage_C: 0.75         # 库存0.30+供给0.25+基差0.20（需求null不参与）\n"
        "fundamental_direction: 中性\n"
        "confidence: 中           # 基础=中（C=0.75<0.80）\n"
        "```\n\n### 技术研判\n\n- coverage_C: 0.99（下一节，不得取用）\n")
    OLD_STYLE = (  # 旧版式：S、C 写成等式链，日期另成一条链
        "# 玻璃（FG）研判日报\n\n## 明日研判\n\n### 基本面因子评分表（v5 新增子节）\n\n#### 因子评分表\n\n" + SCORE_HEADER +
        "| 库存 | 11-23 | 连续6周去库（7179.3→6743.1万重箱，累计-436.2）；天数31.7→31.7持平 | 0 | 30% | 站点 | fresh | 天数不降 |\n"
        "| 供给 | 11-23 | 日熔量14.03→13.99→13.91万吨/日（11-12→11-19→11-23连续两期下降） | +1 | 25% | 站点 | fresh | 连降 |\n"
        "| 需求 | — | 未取得连续观测数据 | null | 25% | — | — | 无序列 |\n"
        "| 基差 | 11-24 | 沙河基差持稳 | 0 | 20% | 站点 | fresh | 持稳 |\n\n"
        "#### 合成结果（按 skill-direction-composer §8.4 计算）\n\n```yaml\n"
        "fundamental_direction: 偏多    # C=0.75 ≥ 0.60 且 S=0.333 ≥ +0.30 → 偏多（S刚过阈值，极弱偏多）\n"
        "confidence: 低           # 基础=中（C=0.75<0.80）→ 持仓背离降一级 → 低\n```\n\n"
        "- C = 0.30 + 0.25 + 0.20 = **0.75**\n"
        "- S = (0.30×0 + 0.25×(+1) + 0.20×0) / 0.75 = (0 + 0.25 + 0) / 0.75 = 0.25 / 0.75 = **0.333**\n\n"
        "### 技术研判\n\n- S = 0.99（下一节，不得取用）\n")

    def test_compose_follows_framework_rules(self):
        # 0 分计入分子与分母，缺失才不计：库存 0 / 供给 +1 / 需求缺失 / 基差 0 → C=0.75、S=1/3，刚过 0.30
        self.assertEqual(FS.compose({"库存": 0, "供给": 1, "需求": None, "基差": 0}), (0.75, 0.3333, "偏多"))
        self.assertEqual(FS.compose({"库存": 2, "供给": 1, "需求": 1, "基差": -1}), (1.0, 0.9, "偏多"))
        self.assertEqual(FS.compose({"库存": None, "供给": None, "需求": -1, "基差": None}), (0.25, -1.0, "中性"))  # 覆盖率不足
        self.assertEqual(FS.compose(dict.fromkeys(FS.FACTOR_NAMES)), (0, None, "中性"))

    def test_change_kind_separates_coverage_from_threshold(self):
        padded = {"库存": 0, "供给": 1, "需求": None, "基差": 0}
        self.assertEqual(FS.change_kind(padded, "库存"), "覆盖率不足")  # 去掉不提供方向的 0 分后跌破 0.60
        self.assertEqual(FS.informative_coverage(padded), 0.25)  # 只有供给 +1 在提供方向
        edged = {"库存": 1, "供给": 1, "需求": -1, "基差": 0}       # S=0.30 恰好等于阈值
        self.assertEqual(FS.compose(edged), (1.0, 0.3, "偏多"))
        self.assertEqual(FS.change_kind(edged, "库存"), "方向分越过阈值")  # 覆盖率仍够，方向分跌回阈值内
        self.assertIsNone(FS.change_kind(edged, "基差"))

    def test_parse_report_new_and_old_styles(self):
        new = FS.parse_report(self.NEW_STYLE, "20990106.md")
        self.assertEqual(new["scores"], {"库存": 0, "供给": 1, "需求": None, "基差": -1})
        self.assertEqual(new["reported"], {"S": -0.067, "C": 0.75, "direction": "中性", "confidence": "中"})
        self.assertEqual(FS.compose(new["scores"]), (0.75, 0.0667, "中性"))
        self.assertEqual((new["raw"]["inventory_t"]["value"], new["raw"]["inventory_t"]["as_of"]), (326.55, "12-04"))
        melt = new["raw"]["daily_melt"]
        self.assertEqual((melt["value"], melt["prev"], melt["chain_length"], melt["as_of"]), (13.94, 13.99, 3, "11-27"))
        self.assertIsNone(new["raw"]["sales_ratio"]["value"])
        old = FS.parse_report(self.OLD_STYLE, "20991125.md")
        self.assertEqual((old["reported"]["S"], old["reported"]["C"], old["reported"]["direction"], old["reported"]["confidence"]),
                         (0.333, 0.75, "偏多", "低"))
        self.assertIsNone(old["raw"]["inventory_t"]["value"])  # 万重箱不是万吨，不换算、留空并写明原因
        self.assertIn("万重箱", old["raw"]["inventory_t"]["reason"] + old["raw"]["inventory_t"].get("note", ""))
        self.assertEqual((old["raw"]["daily_melt"]["value"], old["raw"]["daily_melt"]["as_of"]), (13.91, "11-23"))
        self.assertEqual((new["problems"], old["problems"]), ([], []))

    def test_raw_values_are_strict(self):
        loose = FS.raw_values({"库存": "库存337.32万吨", "供给": "在产产能13.85万吨", "需求": "深加工订单天数10.2天"})
        self.assertIsNone(loose["inventory_t"]["value"])  # 没有「全国样本」词头
        self.assertIsNone(loose["daily_melt"]["value"])
        self.assertIsNone(loose["sales_ratio"]["value"])
        ratio = FS.raw_values({"需求": "销产比 …103→100→88(12-06)→**100(12-07，+12)**"})["sales_ratio"]
        self.assertEqual((ratio["value"], ratio["as_of"]), (100, "12-07"))
        pct = FS.raw_values({"需求": "销产比103%(as_of=12-01,+9↑)波动无趋势"})["sales_ratio"]
        self.assertEqual((pct["value"], pct["as_of"]), (103, "12-01"))
        melt = FS.raw_values({"供给": "日熔量 14.03→…→13.85→13.79 六期连降"})["daily_melt"]
        self.assertEqual((melt["value"], melt["prev"], melt["chain_length"]), (13.79, 13.85, 3))
        self.assertIn("下限", melt["note"])
        mismatch = FS.raw_values({"供给": "日熔量14.03→13.99→13.91万吨/日（11-12→11-23）"})["daily_melt"]
        self.assertIsNone(mismatch["as_of"])  # 日期链与数字链不等长，不配对

    def test_compute_flags_inconsistent_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("20990106.md", self.NEW_STYLE), ("20991125.md", self.OLD_STYLE)):
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                    fh.write(text)
            res = FS.compute(tmp, G.JOURNAL, os.path.join(tmp, "none.json"))
        self.assertEqual([d["consistent"] for d in res["days"]], [False, True])
        self.assertEqual(len(res["problems"]), 1)
        self.assertIn("自报合成与重算不一致", res["problems"][0]["problem"])
        self.assertEqual(res["summary"]["prior_accuracy_1d"]["available"], False)
        self.assertEqual([r["target_date"] for r in FS.panel_rows(res)], ["20990106", "20991125"])

    def test_prior_accuracy_compares_with_always_long(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "metrics.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"days": [
                    {"file": "a.md", "base_close": 100, "target": {"c": 101}},
                    {"file": "b.md", "base_close": 100, "target": {"c": 99}},
                    {"file": "c.md", "base_close": 100, "target": {"c": 100}},  # 平盘：涨跌都不算对
                    {"file": "d.md", "base_close": 100, "target": {"c": 102}},
                    {"file": "e.md", "base_close": None, "target": None}]}, fh)  # 没有可比价格
            days = [{"file": f, "reported": {"direction": d}} for f, d in
                    [("a.md", "偏多"), ("b.md", "偏多"), ("c.md", "偏多"), ("d.md", "偏多"), ("e.md", "偏多"), ("f.md", "中性")]]
            res = FS.prior_accuracy(days, path)
        self.assertEqual((res["non_neutral"], res["priced"], res["correct"], res["accuracy"]), (5, 3, 2, 0.6667))
        self.assertEqual((res["always_long_correct"], res["always_long_accuracy"]), (2, 0.6667))  # 从不看空 → 不可能高于基线
        self.assertIn("2 天没有可比价格", res["reason"])

    def test_prior_vs_trades_groups_by_target_date(self):
        def line(date, direction, pnl):
            entered = pnl is not None
            cells = [date, "FG2703", direction, "878", "858", "886", "daily/x.md", "v7", "已入场" if entered else "观望",
                     "880" if entered else "—", "目标" if entered else "—", "886" if entered else "—",
                     "%+g" % pnl if entered else "—", "否", "备注"]
            return GLASS.journal_row_line(cells)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "journal.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(HEADER + line("2099-01-06", "多", 5) + "\n" + line("2099-01-07", "空", -3) + "\n"
                         + line("2099-01-08", "多", 1) + "\n" + line("2099-01-09", "观望", None) + "\n")
            days = [{"target_date": t, "reported": {"direction": d}} for t, d in
                    [("20990106", "偏多"), ("20990107", "偏多"), ("20990108", "中性"), ("20990109", "偏多"), ("20990110", "偏多")]]
            got = FS.prior_vs_trades(days, path)
        pick = lambda g: (g["signals"], g["entered"], g["wins"], g["net_points"], g["win_rate"])  # noqa: E731
        self.assertEqual(pick(got["同向"]), (1, 1, 1, 5.0, 1.0))
        self.assertEqual(pick(got["反向"]), (1, 1, 0, -3.0, 0.0))
        self.assertEqual(pick(got["观望"]), (1, 0, 0, 0.0, None))
        self.assertEqual(pick(got["先验中性或无表"]), (1, 1, 1, 1.0, 1.0))

    def test_real_reports_pinned_window(self):
        """真实日报（目标日 ≤ 2026-12-18）：19 份评分表全部与自报合成一致；已核对的分布钉死"""
        res = FS.compute()
        days = [d for d in res["days"] if d["target_date"] <= PINNED_UNTIL]
        self.assertEqual(len(days), 19)
        self.assertTrue(all(d["consistent"] for d in days), [d["file"] for d in days if not d["consistent"]])
        self.assertEqual([d["scores"]["库存"] for d in days], [0] * 19)  # 库存天数无新值 → 19 天全是 0
        self.assertEqual([d["scores"]["供给"] for d in days], [1] * 19)  # 日熔量连降 → 19 天全是 +1
        reported = [d["reported"]["direction"] for d in days]
        self.assertEqual((reported.count("偏多"), reported.count("偏空"), reported.count("中性")), (12, 0, 7))
        directional = [d for d in days if d["recomputed"]["direction"] != "中性"]
        self.assertEqual([d["target_date"] for d in directional if d["informative_coverage"] < FS.MIN_COVERAGE],
                         [d["target_date"] for d in directional])  # 12 个方向日全部靠 0 分的库存撑住覆盖率
        a = FS.prior_accuracy(days, None)
        self.assertEqual((a["non_neutral"], a["priced"], a["correct"], a["always_long_correct"]), (12, 9, 7, 7))
        last = {r["target_date"]: r for r in FS.panel_rows(res)}[PINNED_UNTIL]
        self.assertEqual((last["inventory_t"], last["inventory_t_as_of"], last["daily_melt"], last["sales_ratio"]),
                         (326.55, "12-14", 13.79, 104))

    def test_cli_runs(self):
        for extra in ([], ["--json"]):
            run = subprocess.run([sys.executable, "-B", "genesis/scripts/factor_scores.py", *extra],
                                 cwd=ROOT, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
        res = json.loads(run.stdout)
        self.assertEqual(res["summary"]["consistency"]["checked"], res["summary"]["with_table"])  # 每份评分表都取到 S
        self.assertGreaterEqual(res["summary"]["with_table"], 19)
        self.assertIn("不参与三道关", res["note"])


BT = load("balance_table_under_test", "genesis/scripts/balance_table.py")


class BalanceTable(unittest.TestCase):
    """最简平衡表（只读诊断，不参与三道关）：周键容错、恒等式复算、样本口径配对；原始数值只做严格抽取"""

    INV, PROD, DEM = BT.CARD_INVENTORY, BT.CARD_PRODUCTION, BT.CARD_DEMAND
    MONDAYS = [dt.date(2025, 10, 27) + dt.timedelta(days=7 * i) for i in range(8)]      # 2025 年 ISO 第 44–51 周的周一
    STOCK = [100.0, 103.5, 101.0, 104.2, 103.9, 103.9]          # 周变化 +3.5、−2.5、+3.2、−0.3、0.0，各不相同
    CHANGES = [b - a for a, b in zip(STOCK, STOCK[1:])]

    def weekly(self, lead, gap=False):
        """合成周度数据（周键、库存都换成 ISO 周一，便于推出预期）：
        上游表需按「供应 − Δ库存 ÷ 7」倒推，但周键比库存所在的 ISO 周早 lead 周；另放一个 2025 年不存在的第 53 周"""
        inventory = {d.isoformat(): v for d, v in zip(self.MONDAYS[1:], self.STOCK)}
        if gap:      # 少记一周（如假期）：相隔 14 天的两点不算周变化
            inventory.pop(self.MONDAYS[3].isoformat())
        supply, demand = {}, {}
        for i, delta in enumerate(self.CHANGES):
            key = "%d年第%d周" % self.MONDAYS[i + 2 - lead].isocalendar()[:2]
            supply[key], demand[key] = 293.0, round(293.0 - delta / 7, 2)
        key = "%d年第%d周" % self.MONDAYS[1 - lead].isocalendar()[:2]   # 没有前一周库存可比的一周
        supply[key], demand[key] = 293.0, 293.0
        supply["2025年第53周"] = demand["2025年第53周"] = 293.0
        return {"序列": {"供应": supply, "上游表需": demand}}, {"序列": {"全国库存": inventory}}

    def test_national_identity_follows_the_alignment_and_skips_bad_keys(self):
        for lead in (0, 1):
            for gap in (False, True):
                with self.subTest(lead=lead, gap=gap):
                    sd, inv = self.weekly(lead, gap)
                    res = BT.national_identity(sd["序列"], inv["序列"])
                    rows = {r["shift"]: r for r in res["shifts"]}
                    self.assertEqual(res["unmapped_keys"], ["2025年第53周"])              # 认不出的周键跳过并计数
                    self.assertEqual(res["net_weeks"], 6)
                    self.assertEqual(res["change_weeks"], 3 if gap else 5)                # 相隔 14 天的两点不算周变化
                    self.assertEqual(rows[-lead]["n"], res["change_weeks"])               # 多错开一周，首（末）周就配不上
                    self.assertEqual(rows[0 if lead else -1]["n"], res["change_weeks"] - lead)
                    self.assertEqual(res["adjacent_shifts"], [-1, 0])
                    if gap:
                        continue
                    self.assertEqual((rows[-lead]["n"], rows[-lead]["within_tol"]), (5, 5))  # 对齐正确的偏移：逐周吻合
                    self.assertEqual(rows[0 if lead else -1]["within_tol"], 0)           # 错开一周：一个都不吻合
                    self.assertEqual((res["within_tol_adjacent"], res["n_adjacent"]), (5, 5))
                    self.assertAlmostEqual(res["std_change"], (sum((c - 0.78) ** 2 for c in self.CHANGES) / 4) ** 0.5, places=9)

    def test_sample_identity_pairs_by_data_date_and_never_guesses(self):
        snapshots = {
            "2026-11-09": {self.INV: {"值": "337.69", "环比": "-7.29 ↓", "数据日期": "2026-11-09"}},
            "2026-11-12": {self.PROD: {"值": "14.03", "环比": "0.00", "数据日期": "2026-11-12"},
                           self.DEM: {"值": "15.07", "环比": "-0.07 ↓", "数据日期": "2026-11-12"}},
            "2026-12-10": {self.PROD: {"值": "13.99", "环比": "0", "数据日期": "2026-12-10"},
                           self.DEM: {"值": "14.04", "环比": "0", "数据日期": "2026-12-10"}},
            "2026-12-17": {self.PROD: {"值": "—", "环比": "0", "数据日期": "2026-12-17"},
                           self.DEM: {"值": "14.04", "环比": "0", "数据日期": "2026-12-17"}},
        }
        res = BT.sample_identity(snapshots)
        first, second = res["rows"]
        self.assertEqual((first["implied_change"], first["residual"], first["matches"]), (-7.28, 0.01, True))
        self.assertEqual((first["inventory_date"], first["gap_days"]), ("2026-11-09", 3))
        self.assertIn("没有样本库存快照", second["note"])                           # 配不上就留空并写明原因
        self.assertNotIn("residual", second)
        self.assertEqual((res["n_computable"], res["n_comparable"], res["n_matched"]), (2, 1, 1))

    def test_profile_and_number_parsing_are_literal(self):
        self.assertEqual([BT.parse_number(x) for x in ("337.69", "-7.29 ↓", "102%", "+8 ↑", 939)],
                         [337.69, -7.29, 102.0, 8.0, 939.0])
        for bad in ("1,234.5", "约 300", "329-331", "—", "", None, True):
            self.assertIsNone(BT.parse_number(bad), bad)
        self.assertIsNone(BT.monday_of(2025, 53))                 # 2024、2025 年都只有 52 个 ISO 周
        self.assertIsNone(BT.monday_of(2024, 53))
        self.assertEqual(BT.monday_of(2026, 53), dt.date(2026, 12, 28))
        week = BT.profile("测试", {"2025年第2周": 7.0, "2025年第53周": 5.0, "2025年第1周": 5.0}, "单位")
        self.assertEqual((week["key_kind"], week["first_key"], week["last_key"]), ("week", "2025年第1周", "2025年第53周"))
        self.assertEqual((week["keys_not_iso_week"], week["n_at_min"]), (["2025年第53周"], 2))
        self.assertEqual((week["longest_identical_run"], week["longest_run_keys"]), (1, ("2025年第1周", "2025年第1周")))   # 按时间先后数：5、7、5
        self.assertIn(3, week["missing_week_numbers"]["2025"])
        day = BT.profile("测试", {"2026-11-09": 337.69, "2026-11-12": 337.69, "2026-11-19": 337.32, "无法识别": 1.0}, "单位")
        self.assertEqual((day["key_kind"], {k: v for k, v in day["weekday_counts"].items() if v}),
                         ("date", {"一": 1, "四": 2, "无法识别": 1}))
        self.assertEqual((day["min"], day["max"], day["n_at_min"], day["longest_identical_run"]), (1.0, 337.69, 1, 2))
        self.assertEqual(day["longest_run_keys"], ("2026-11-09", "2026-11-12"))

    def test_real_snapshot_runs_read_only(self):
        if not os.path.exists(BT.DEFAULT_DIR):
            self.skipTest("没有导入数据")
        res = BT.compute()
        self.assertEqual(len(res["independence"]), 6)
        self.assertEqual(res["national_identity"]["unmapped_keys"], ["2022年第53周", "2022年第54周", "2024年第53周"])
        self.assertEqual((res["sample_identity"]["n_computable"], res["sample_identity"]["n_matched"]), (2, 1))
        self.assertEqual([r["derivation"] for r in res["independence"] if r["name"] == "上游表需"], ["派生量：由库存变化倒推"])
        self.assertIn("不参与三道关", res["note"])
        for extra in ([], ["--json"]):
            run = subprocess.run([sys.executable, "-B", "genesis/scripts/balance_table.py", *extra],
                                 cwd=ROOT, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["national_identity"]["net_weeks"], 253)


if __name__ == "__main__":
    unittest.main()
