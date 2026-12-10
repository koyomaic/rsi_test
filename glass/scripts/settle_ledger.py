#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""settle_ledger.py — 阶段A 结算的确定性执行（A2+A3 一体；研究员只复核与汇报）

用法：
  python3 glass/scripts/settle_ledger.py --date 20261204            # 结算台账中 目标交易日=20261204 的待结算行 + 重算 performance
  python3 glass/scripts/settle_ledger.py --date 20261204 --dry-run  # 只打印判定链，不写任何文件
  python3 glass/scripts/settle_ledger.py --perf-only                # 仅幂等重算 performance.json（A3/B7/B8 重放）
  python3 glass/scripts/settle_ledger.py --date 20261214 --journal <影子台账>   # 结算指定台账（影子对照与现役用同一结算脚本）
行为：
  · 处理所有「状态=待结算」行（含目标日<--date 的遗留行，各自取对应交易日行情）
  · 行情取 CZCE 官方日表（czce_daily 同源同缓存）；取不到 → 状态=数据缺失、盈亏留空
  · 判定链逐条写入该行备注【结算A …执行·脚本】，供研究员复核（L0 规则已编码，脚本构造下违规恒=否）
  · 结算完成后从台账全量重算 performance.json（notes 逐笔清单为确定性生成；研报叙事由研究员追加）
  · 已结算行（非待结算）一律不碰【L0 冻结：已结算行不得回改】
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import lib_glass as L  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="结算目标日，默认今天")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--perf-only", action="store_true")
    ap.add_argument("--journal", default=L.JOURNAL, help="台账路径（默认主台账；影子对照时传影子工作区的台账）")
    ap.add_argument("--perf", default=None, help="指标文件路径（默认与 --journal 同目录下的 performance.json）")
    args = ap.parse_args()
    journal = args.journal
    perf_path = args.perf or os.path.join(os.path.dirname(os.path.abspath(journal)), "performance.json")

    target = L.norm_date(args.date) if args.date else dt.date.today().strftime("%Y%m%d")
    rows = L.journal_parse(journal)
    if not rows:
        print(json.dumps({"error": "台账无数据行"}, ensure_ascii=False), file=sys.stderr)
        return 1

    report = {"target_date": target, "dry_run": args.dry_run, "settled": [], "skipped": 0}

    if not args.perf_only:
        # A2：结算 目标交易日=D 的行 + 遗留行(目标日<D)；目标日>D 的待结算行属于未来轮次，不碰
        tnum = int(target)
        pending = [r for r in rows
                   if r["cells"][L.C_STATUS] == "待结算"
                   and int(L.norm_date(r["cells"][L.C_DATE])) <= tnum]
        pending.sort(key=lambda r: r["cells"][L.C_DATE])
        lines = open(journal, "r", encoding="utf-8").read().splitlines()
        for r in pending:
            c = r["cells"]
            rdate = L.norm_date(c[L.C_DATE])
            short = L.norm_contract(c[L.C_CONTRACT])
            text, cached, src = L.czce_fetch(rdate)
            bar = L.czce_one(text, short) if text else None
            res = L.settle_row(c, bar) if bar else {
                "status": "数据缺失", "entry": "—", "exit_type": "—", "exit_price": "—",
                "pnl": "—", "viol": "—", "trace": f"CZCE {rdate} 日表不可得({src})"}
            today = dt.date.today().isoformat()
            note = (f"【结算A {today}执行·glass/scripts】{res['trace']}。"
                    f"数据源：CZCE官方日表{rdate}（czce_daily.py{'，缓存' if cached else ''}）。")
            new_cells = list(c)
            new_cells[L.C_STATUS] = res["status"]
            new_cells[L.C_ENTRY] = res["entry"]
            new_cells[L.C_EXITTYPE] = res["exit_type"]
            new_cells[L.C_EXIT] = res["exit_price"]
            new_cells[L.C_PNL] = res["pnl"]
            new_cells[L.C_VIOL] = res["viol"]
            new_cells[L.C_NOTE] = (c[L.C_NOTE] + " " + note).strip()
            lines[r["idx"]] = L.journal_row_line(new_cells)
            r["cells"] = new_cells
            report["settled"].append({
                "row_date": c[L.C_DATE], "contract": c[L.C_CONTRACT], "dir": c[L.C_DIR],
                "trigger/stop/target": f"{c[L.C_TRIG]}/{c[L.C_STOP]}/{c[L.C_TARGET]}",
                "result": {k: res[k] for k in ("status", "entry", "exit_type", "exit_price", "pnl", "viol")},
                "trace": res["trace"]})
        report["skipped"] = sum(1 for r in rows if r["cells"][L.C_STATUS] == "待结算") - len(report["settled"])
        if not pending:
            report["note"] = "无待结算行（A2：如实汇报，不重复追加）"
        if not args.dry_run and pending:
            with open(journal, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")

    perf = L.perf_compute(rows, f"{target[:4]}-{target[4:6]}-{target[6:]}")
    if not args.dry_run:
        with open(perf_path, "w", encoding="utf-8") as fh:
            json.dump(perf, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    report["performance"] = perf
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
