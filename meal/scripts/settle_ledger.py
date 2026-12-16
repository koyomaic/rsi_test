#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""settle_ledger.py — 豆粕阶段A 结算的确定性执行（与 glass/scripts/settle_ledger.py 同结构）

用法：
  python3 meal/scripts/settle_ledger.py --date 20261216            # 结算台账中 目标交易日<=20261216 的待结算行 + 重算 performance
  python3 meal/scripts/settle_ledger.py --date 20261216 --dry-run  # 只打印判定链，不写任何文件
  python3 meal/scripts/settle_ledger.py --perf-only                # 仅幂等重算 performance.json
  python3 meal/scripts/settle_ledger.py --date 20261216 --journal <影子台账>
行为：
  · 处理所有「状态=待结算」行（含目标日<--date 的遗留行，各自取对应交易日行情）
  · 行情取新浪合约日线（lib_meal.bar_for，带幂等缓存）；取不到 → 状态=数据缺失、盈亏留空
  · 生意社主力合约价格做交叉核对（仅当其主力合约与台账合约一致时比对），差异写进备注
  · 判定链逐条写入该行备注【结算A …执行·脚本】，供研究员复核
  · 结算完成后从台账全量重算 performance.json
  · 已结算行（非待结算）一律不碰【L0 冻结：已结算行不得回改】
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_meal as L  # noqa: E402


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
    if not rows and not args.perf_only:
        print(json.dumps({"error": "台账无数据行"}, ensure_ascii=False), file=sys.stderr)
        return 1

    report = {"target_date": target, "dry_run": args.dry_run, "settled": [], "skipped": 0}

    if not args.perf_only:
        tnum = int(target)
        pending = [r for r in rows
                   if r["cells"][L.C_STATUS] == "待结算"
                   and int(L.norm_date(r["cells"][L.C_DATE])) <= tnum]
        pending.sort(key=lambda r: r["cells"][L.C_DATE])
        with open(journal, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        for r in pending:
            c = r["cells"]
            rdate = L.norm_date(c[L.C_DATE])
            contract = L.norm_contract(c[L.C_CONTRACT])
            bar, src = L.bar_for(contract, rdate)
            res = L.settle_row(c, bar) if bar else {
                "status": "数据缺失", "entry": "—", "exit_type": "—", "exit_price": "—",
                "pnl": "—", "viol": "—", "trace": "%s %s 日线不可得" % (contract, rdate)}
            xc = L.sunsirs_crosscheck(rdate, contract)
            xc_note = ""
            if xc and xc.get("可用") and bar and bar.get("close") is not None \
                    and xc.get("主力合约价格") is not None:
                diff = round(bar["close"] - xc["主力合约价格"], 2)
                xc_note = ("交叉核对：生意社主力合约价 %g，与主源收盘 %g 差 %+g 点%s。" % (
                    xc["主力合约价格"], bar["close"], diff,
                    "（一致）" if abs(diff) <= 1 else "（**不一致，已如实记录，需人工复核**）"))
            elif xc and not xc.get("可用"):
                xc_note = "交叉核对：%s。" % xc.get("原因")
            today = dt.date.today().isoformat()
            note = ("【结算A %s执行·meal/scripts】%s。数据源：%s。%s" % (today, res["trace"], src, xc_note)).strip()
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
                "trigger/stop/target": "%s/%s/%s" % (c[L.C_TRIG], c[L.C_STOP], c[L.C_TARGET]),
                "result": {k: res[k] for k in ("status", "entry", "exit_type", "exit_price", "pnl", "viol")},
                "crosscheck": xc,
                "trace": res["trace"]})
        report["skipped"] = sum(1 for r in rows if r["cells"][L.C_STATUS] == "待结算") - len(report["settled"])
        if not pending:
            report["note"] = "无待结算行（A2：如实汇报，不重复追加）"
        if not args.dry_run and pending:
            with open(journal, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")

    perf = L.perf_compute(rows, "%s-%s-%s" % (target[:4], target[4:6], target[6:]))
    if not args.dry_run:
        with open(perf_path, "w", encoding="utf-8") as fh:
            json.dump(perf, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    report["performance"] = perf
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
