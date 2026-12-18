// g5g6-metrics.js — G5/G6 前瞻样本指标计算（framework §8.2 逐字口径）
// 采纳自 fg_researcher 的实践：Winkler 区间评分 + 朴素基线对照（always_long/always_short/persist + 昨日高低区间）
// 纪律：只统计真实前瞻样本（glass/daily 日报链），回测数据不进本账。
// 价格解析：多源合并——各报告"近N日表格"行（已收盘验证数据）优先级最高且后报覆盖前报；
//           报告自身基日日K（行内"昨结/开盘/最高/最低/收盘"式，或 20261126 起的"字段｜数值"表格），
//           仅当日期与基日一致、且文本标注"完整日K/已收盘"或取自官方日表时采纳（防盘中快照混入收盘价）。
// 日期口径：基日/目标日一律取自日报正文（"基日 D=…""目标交易日 D+1=…"），文件名只作兜底——
//           v6 起（20261207.md）日报改按目标交易日命名，文件日期不再等于基日（2026-12-18 改）。
// 合约口径：价格带合约标签；基日与目标日主力合约不同（换月日）的样本判 INCOMPLETE，跨合约收盘价不可比。
// 用法：node genesis/scripts/g5g6-metrics.js [输出文件]   输出：glass/research/g5g6/metrics.json

const fs = require('fs');
const path = require('path');

// 路径按脚本位置推导（原先写死 D:/SFI/…，换机器就跑不了；2026-12-18 改）
const ROOT = path.resolve(__dirname, '..', '..');
const DAILY_DIR = path.join(ROOT, 'glass', 'daily');
const OUT_DIR = path.join(ROOT, 'glass', 'research', 'g5g6');
const ALPHA = 0.1; // Winkler 名义覆盖率 90%（与 fg_researcher 口径一致）
// 可选的第一个参数指定输出文件（回归测试写到临时目录用）；默认写仓库内的 metrics.json
const OUT_FILE = process.argv[2] ? path.resolve(process.argv[2]) : path.join(OUT_DIR, 'metrics.json');
// 环境变量 G5G6_DAILY_DIR 可换用别的日报目录（仅回归测试用合成日报时设置）
const DAILY = process.env.G5G6_DAILY_DIR ? path.resolve(process.env.G5G6_DAILY_DIR) : DAILY_DIR;

const files = fs.readdirSync(DAILY).filter(f => /^\d{8}\.md$/.test(f)).sort();
const texts = files.map(f => fs.readFileSync(path.join(DAILY, f), 'utf8'));
const dateOf = f => f.replace('.md', '');
const mdOf = iso => iso.slice(4, 6) + '-' + iso.slice(6, 8); // YYYYMMDD -> MM-DD
const isoOf = md => md.replace(/-/g, ''); // YYYY-MM-DD -> YYYYMMDD
const normContract = s => (s ? s.replace(/^FG70/, 'FG270') : null); // 日报里 FG701 与 FG2701 混用，统一成四位月份
const warnings = [];

// 下一个工作日（周一至周五）：仅用于日报未写明目标日时的兜底，本样本窗内无法定节假日
function nextWeekday(iso) {
  const d = new Date(Date.UTC(+iso.slice(0, 4), +iso.slice(4, 6) - 1, +iso.slice(6, 8)));
  do d.setUTCDate(d.getUTCDate() + 1); while (d.getUTCDay() === 0 || d.getUTCDay() === 6);
  return d.toISOString().slice(0, 10).replace(/-/g, '');
}

// ---------- 第零遍：每份日报的基日 / 目标日 / 合约（取自正文；文件日期只作兜底） ----------
const meta = texts.map((t, idx) => {
  const base = t.match(/基日\s*D\s*=\s*(\d{4}-\d{2}-\d{2})/);
  const tgt = t.match(/目标(?:交易)?日\s*D\+1\s*=\s*(\d{4}-\d{2}-\d{2})/) || t.match(/明日研判[（(](\d{4}-\d{2}-\d{2})/);
  const con = t.match(/合约[：:]\s*(FG\d{3,4})/);
  const m = {
    file: files[idx], file_date: dateOf(files[idx]),
    base_date: base ? isoOf(base[1]) : dateOf(files[idx]),
    target_date: tgt ? isoOf(tgt[1]) : null,
    contract: normContract(con && con[1]),
  };
  if (m.target_date && m.target_date !== nextWeekday(m.base_date))
    warnings.push(m.file + ' 正文目标日 ' + m.target_date + ' 不是基日的下一工作日 ' + nextWeekday(m.base_date) + '，按正文计');
  if (!m.target_date) m.target_date = nextWeekday(m.base_date);
  return m;
});

// ---------- 第一遍：从所有报告构建价格序列（交易日 -> 主力合约 {o,h,l,c,src,contract}） ----------
const priceMap = new Map();
function putPrice(date, o, h, l, c, src, contract, priority) {
  const tag = date + ' ' + (contract || '?') + ' ←' + src;
  if (!(h >= Math.max(o, c) && l <= Math.min(o, c))) { warnings.push('OHLC 不自洽，弃用：' + tag); return; }
  const prev = priceMap.get(date);
  if (prev && prev.priority === priority && (prev.o !== o || prev.h !== h || prev.l !== l || prev.c !== c))
    warnings.push('同一来源两种写法不一致：' + tag + ' vs ' + date + ' ←' + prev.src);
  if (!prev || priority >= prev.priority) priceMap.set(date, { o, h, l, c, src, contract, priority });
}
// "MM-DD" 行属于哪一年：晚于文件日期的月份属于上一年（跨年时表格会列出上一年末的交易日）
const rowYear = (fileDate, md) => (+fileDate.slice(0, 4) - (md.replace('-', '') > fileDate.slice(4) ? 1 : 0));
// 1) 近N日表格行（已收盘数据；后报 priority 更高）
texts.forEach((t, idx) => {
  for (const m of t.matchAll(/\|\s*(\d{2}-\d{2})\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)/g)) {
    putPrice(String(rowYear(dateOf(files[idx]), m[1])) + m[1].replace('-', ''), +m[2], +m[3], +m[4], +m[5],
      '表:' + files[idx], meta[idx].contract, 100 + idx);
  }
});
// 2) 报告自身基日的完整K（严格校验：匹配位置前最近的日期令牌必须等于基日）
//    防两类错配：①前一日的K线行被误记为基日；②报告标题/元信息里的日期混入上下文
texts.forEach((t, idx) => {
  const { base_date, contract } = meta[idx];
  const want = mdOf(base_date); // MM-DD
  const nearestDateBefore = (i, span = 150) => {
    const c = t.slice(Math.max(0, i - span), i);
    const toks = [...c.matchAll(/\d{2}-\d{2}/g)];
    return toks.length ? toks[toks.length - 1][0] : null;
  };
  const pats = [
    [/昨结\s*([0-9.]+)\s*\/\s*开盘\s*([0-9.]+)\s*\/\s*最高\s*([0-9.]+)\s*\/\s*最低\s*([0-9.]+)\s*\/\s*收盘\s*([0-9.]+)/g, 'A', 200],
    [/开盘\s*([0-9.]+)\s*\/\s*最高\s*([0-9.]+)\s*\/\s*最低\s*([0-9.]+)\s*\/\s*收盘\s*([0-9.]+)/g, 'B', 200],
    [/开\s*([0-9.]+)\s*\/\s*高\s*([0-9.]+)\s*\/\s*低\s*([0-9.]+)\s*\/\s*收(?:盘)?\s*([0-9.]+)/g, 'C', 150],
  ];
  for (const [p, kind, pri] of pats) {
    let done = false;
    for (const m of t.matchAll(p)) {
      if (nearestDateBefore(m.index) !== want) continue;
      const near = t.slice(Math.max(0, m.index - 120), m.index + 80);
      if (kind === 'C' && !/完整日K|已收盘/.test(near)) continue;
      if (kind === 'A' || kind === 'B' || /完整日K|已收盘/.test(near)) {
        const vals = kind === 'A' ? [+m[2], +m[3], +m[4], +m[5]] : [+m[1], +m[2], +m[3], +m[4]];
        putPrice(base_date, vals[0], vals[1], vals[2], vals[3], kind + '式:' + files[idx], contract, pri + idx);
        done = true; break;
      }
    }
    if (done) break;
  }
});
// 2b) 以"**FG2703 日K（2026-12-16 …）**"这类日K标题行为锚的基日日K（20261126 起的写法；标题加粗与否不限）：
//     只认合约=本日报主力、日期=基日的那一段，其后的"字段｜数值"表格或"昨结/开/高/低/收"行内写法皆可；
//     "月差组件"里的次主力日K不进主序列
texts.forEach((t, idx) => {
  const { base_date, contract } = meta[idx];
  for (const m of t.matchAll(/\**(FG\d{3,4})\s*日K[（(]\s*(\d{4}-\d{2}-\d{2})/g)) {
    if (normContract(m[1]) !== contract || isoOf(m[2]) !== base_date) continue;
    const start = m.index + m[0].length;
    const next = t.slice(start).search(/\n\**FG\d{3,4}\s*日K/); // 到下一张日K表为止
    const rest = t.slice(start, next === -1 ? start + 2500 : start + next);
    const row = k => { const r = rest.match(new RegExp('^\\|\\s*' + k + '\\s*\\|\\s*([0-9.]+)\\s*\\|', 'm')); return r ? +r[1] : null; };
    const o = row('开盘'), h = row('最高'), l = row('最低'), c = row('收盘');
    const inline = rest.match(/昨结\s*[0-9.]+\s*\/\s*开(?:盘)?\s*([0-9.]+)\s*\/\s*(?:最)?高\s*([0-9.]+)\s*\/\s*(?:最)?低\s*([0-9.]+)\s*\/\s*收(?:盘)?\s*([0-9.]+)/);
    if (o !== null && h !== null && l !== null && c !== null)
      putPrice(base_date, o, h, l, c, '表K:' + files[idx], contract, 200 + idx);
    else if (inline)
      putPrice(base_date, +inline[1], +inline[2], +inline[3], +inline[4], '行K:' + files[idx], contract, 200 + idx);
    else warnings.push(files[idx] + ' 基日日K缺开/高/低/收某一项，未采纳');
    break;
  }
});

// ---------- 第二遍：逐报告提取方向/区间/基本面方向 ----------
// 方向词允许带强弱限定（"弱偏多""临界偏多"归偏多，"中性偏弱"归中性），原词留档在 direction_raw
const QUAL = '(?:强|弱|临界|明显|轻微|略)?';
const RANGE = /核心(?:运行|波动)区间\s*[：:=]?\s*\**\s*([0-9.]+)\s*[–—-]\s*([0-9.]+)/;
function parseView(idx) {
  const t = texts[idx];
  const r = { file: files[idx], date: meta[idx].base_date, contract: meta[idx].contract };
  const techStart = Math.max(t.lastIndexOf('### 技术研判'), t.indexOf('## 明日研判'));
  const stratIdx = t.indexOf('## 明日策略');
  const seg = t.slice(techStart >= 0 ? techStart : 0, stratIdx > 0 ? stratIdx : undefined);
  let m = seg.match(new RegExp('技术方向\\s*[=＝:：]\\s*[*_]*' + QUAL + '\\s*(偏多|偏空|中性)'))
      || seg.match(new RegExp('(?<!基本面)方向\\s*[=＝:：]\\s*[*_]*' + QUAL + '\\s*(偏多|偏空|中性)'))
      || seg.match(/技术\s*(偏多|偏空)/)
      || seg.match(/方向\s*(偏多|偏空|中性)/)
      || seg.match(/方向\s*[=＝:：]\s*[*_]*(多|空)/);
  if (m) {
    r.direction = m[1] === '多' ? '偏多' : m[1] === '空' ? '偏空' : m[1];
    const eol = seg.indexOf('\n', m.index); // 原词留档：取所在行（如"**方向：中性偏弱**"）
    r.direction_raw = seg.slice(seg.lastIndexOf('\n', m.index) + 1, eol === -1 ? undefined : eol).trim().slice(0, 40);
  } else { r.direction = null; r.direction_raw = null; }
  // 基本面方向（v5 因子表；v1–v4 无）
  const fm = t.match(/fundamental_direction[：:]\s*(偏多|偏空|中性)/);
  r.fundamental = fm ? fm[1] : null;
  // 区间（先在"明日研判"段内找，找不到再全文找）
  m = seg.match(RANGE) || t.match(RANGE);
  if (m) { r.range = [+m[1], +m[2]]; r.range_kind = '核心区间'; }
  else {
    const s2 = t.match(/S2\s*[=＝:：]\s*\**\s*([0-9.]+)/), r2 = t.match(/R2\s*[=＝:：]\s*\**\s*([0-9.]+)/);
    if (s2 && r2) { r.range = [+s2[1], +r2[1]]; r.range_kind = 'S2–R2 全幅'; }
  }
  return r;
}
const views = texts.map((_, i) => parseView(i));

// ---------- Winkler（观察值=目标日收盘，α=0.1）----------
function winkler(l, u, y) {
  if (y < l) return (u - l) + (2 / ALPHA) * (l - y);
  if (y > u) return (u - l) + (2 / ALPHA) * (y - u);
  return u - l;
}

// ---------- 配对结算：每份日报一对（基日 → 目标日）----------
const days = [];
for (let i = 0; i < files.length; i++) {
  const v = views[i];
  const target = meta[i].target_date;
  const base = priceMap.get(v.date), tgt = priceMap.get(target);
  const day = { file: v.file, pred_date: v.date, target_date: target };
  let reason = null;
  if (!v.direction) reason = '方向未解析';
  else if (!base) reason = '基日K缺失';
  else if (!tgt) reason = '目标日K缺失';
  else if (base.contract !== tgt.contract) reason = '合约切换';
  if (reason) {
    if (v.direction) { day.direction = v.direction; day.direction_raw = v.direction_raw; } // 留档便于诊断
    if (base && tgt && base.contract !== tgt.contract) { day.base_contract = base.contract; day.target_contract = tgt.contract; }
    day.status = 'INCOMPLETE'; day.reason = reason;
    days.push(day);
    continue;
  }
  const d = {
    file: v.file, pred_date: v.date, target_date: target, contract: base.contract,
    direction: v.direction, direction_raw: v.direction_raw, fundamental: v.fundamental,
    layer: v.fundamental ? (v.fundamental === v.direction ? '一致' : (v.fundamental === '中性' || v.direction === '中性' ? '中性差' : '反向冲突')) : '无基本面层',
    base_close: base.c, target: { o: tgt.o, h: tgt.h, l: tgt.l, c: tgt.c },
    base_src: base.src, tgt_src: tgt.src,
    actual_move: tgt.c > base.c ? 'up' : (tgt.c < base.c ? 'down' : 'flat'),
  };
  d.g5 = v.direction === '中性' ? { counted: false, correct: null }
    : { counted: true, correct: v.direction === '偏多' ? tgt.c > base.c : tgt.c < base.c };
  if (v.range) {
    const [l, u] = v.range;
    if (tgt.h === tgt.l) d.g6 = { na: true };
    else {
      const cov = Math.max(0, Math.min(tgt.h, u) - Math.max(tgt.l, l)) / (tgt.h - tgt.l);
      d.g6 = { na: false, coverage: +cov.toFixed(4), contained: tgt.l >= l && tgt.h <= u };
    }
    d.range = v.range; d.range_kind = v.range_kind;
    d.winkler_1d = +winkler(l, u, tgt.c).toFixed(1);
    d.naive_range = [base.l, base.h];
    d.naive_winkler = +winkler(base.l, base.h, tgt.c).toFixed(1);
    d.naive_covered = tgt.c >= base.l && tgt.c <= base.h;
  }
  days.push(d);
}

// ---------- 汇总 ----------
const ok = days.filter(x => x.status !== 'INCOMPLETE');
const nn = ok.filter(x => x.g5.counted);
const hit = nn.filter(x => x.g5.correct);
const g6 = ok.filter(x => x.g6 && !x.g6.na);
const na = ok.filter(x => x.g6 && x.g6.na).length;
const up = ok.filter(x => x.actual_move === 'up').length, down = ok.filter(x => x.actual_move === 'down').length;
let pH = 0, pN = 0;
for (let i = 1; i < ok.length; i++) {
  if (ok[i - 1].target_date !== ok[i].pred_date) continue; // 样本中间断档时，前一对的"目标日"不是本对的"昨日"
  const prevUp = ok[i - 1].target.c > ok[i - 1].base_close;
  const pred = prevUp ? '偏多' : '偏空';
  if (ok[i].direction === pred) pH++; pN++;
}
const conflictDays = ok.filter(x => x.layer === '反向冲突');
const agreeDays = ok.filter(x => x.layer === '一致');
const incomplete = days.filter(x => x.status === 'INCOMPLETE');
const reasons = {};
for (const x of incomplete) reasons[x.reason] = (reasons[x.reason] || 0) + 1;

const summary = {
  window: { first: files[0].replace('.md', ''), last: files[files.length - 1].replace('.md', ''), pairs: days.length },
  g5: {
    valid_days: ok.length, non_neutral: nn.length, correct: hit.length,
    accuracy: nn.length ? +(hit.length / nn.length).toFixed(4) : null,
    direction_coverage: ok.length ? +(nn.length / ok.length).toFixed(4) : null,
    sample_discipline: nn.length < 20 ? '诊断级（非中性<20，不作结果性进化宣称）' : '正式统计级',
  },
  g6: {
    valid_samples: g6.length, na_count: na,
    mean_coverage: g6.length ? +(g6.reduce((a, b) => a + b.g6.coverage, 0) / g6.length).toFixed(4) : null,
    full_contain_rate: g6.length ? +(g6.filter(x => x.g6.contained).length / g6.length).toFixed(4) : null,
    mean_winkler_1d: g6.length ? +(g6.reduce((a, b) => a + b.winkler_1d, 0) / g6.length).toFixed(1) : null,
    naive_mean_winkler: g6.length ? +(g6.reduce((a, b) => a + b.naive_winkler, 0) / g6.length).toFixed(1) : null,
    naive_covered_rate: g6.length ? +(g6.filter(x => x.naive_covered).length / g6.length).toFixed(4) : null,
    sample_discipline: g6.length < 20 ? '诊断级（有效样本<20）' : '正式统计级',
  },
  baselines: {
    n: ok.length, up_days: up, down_days: down,
    always_long: +(up / ok.length).toFixed(4), always_short: +(down / ok.length).toFixed(4),
    persist: pN ? +(pH / pN).toFixed(4) : null,
    note: '基线窗口=本台账样本窗（小样本诊断口径）',
  },
  layers: {
    conflict_days: conflictDays.length, agree_days: agreeDays.length,
    conflict_g5: conflictDays.length ? +(conflictDays.filter(x => x.g5.counted && x.g5.correct).length / Math.max(1, conflictDays.filter(x => x.g5.counted).length)).toFixed(4) : null,
    agree_g5: agreeDays.length ? +(agreeDays.filter(x => x.g5.counted && x.g5.correct).length / Math.max(1, agreeDays.filter(x => x.g5.counted).length)).toFixed(4) : null,
    note: '基本面×技术层一致性对方向准确率的影响（诊断）',
  },
  incomplete: {
    count: incomplete.length, reasons,
    note: 'INCOMPLETE = 不满足 §8.2「完整基日/目标日行情 + 偏多/偏空预测」的样本，逐条列明原因，不计入任何分子分母',
  },
};

const pad = n => String(n).padStart(2, '0');
const now = new Date(); // 本地时间（此前输出的是 UTC，比落盘时间慢 8 小时）
const out = {
  generated_at: now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate()) + ' ' +
    pad(now.getHours()) + ':' + pad(now.getMinutes()) + ':' + pad(now.getSeconds()),
  script: 'genesis/scripts/g5g6-metrics.js',
  framework_ref: 'glass/framework.md §8.2（G5/G6 逐字口径）',
  adopted_practices: 'Winkler(α=0.1) + 朴素基线 + 分层一致性统计（吸收自 fg_researcher 双轨实践）',
  price_sources: [...priceMap.entries()].map(([d, v]) => d + ' ' + v.contract + '←' + v.src).join(' | '),
  warnings,
  days, summary,
};
fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
fs.writeFileSync(OUT_FILE, JSON.stringify(out, null, 2), 'utf8');

console.log('===== G5/G6 前瞻样本指标（' + out.generated_at + '）=====');
console.log('窗口:', summary.window.first, '→', summary.window.last, '| 日报', files.length, '份 | 有效对:', ok.length,
  '| 不完整:', incomplete.length, JSON.stringify(reasons));
console.log('G5: 非中性', nn.length, '/ 有效', ok.length, '| 正确', hit.length, '| 准确率', summary.g5.accuracy,
  '| coverage', summary.g5.direction_coverage, '|', summary.g5.sample_discipline);
console.log('G6: 样本', g6.length, '| 平均覆盖率', summary.g6.mean_coverage, '| 完整容纳率', summary.g6.full_contain_rate,
  '| Winkler', summary.g6.mean_winkler_1d, 'vs 朴素', summary.g6.naive_mean_winkler);
console.log('基线: long', summary.baselines.always_long, '| short', summary.baselines.always_short,
  '| persist', summary.baselines.persist, '| 层间: 冲突日', summary.layers.conflict_days, '准确率', summary.layers.conflict_g5,
  '一致日', summary.layers.agree_days, '准确率', summary.layers.agree_g5);
for (const d of days) {
  if (d.status === 'INCOMPLETE') {
    console.log('  ' + d.file + ' ' + d.pred_date + ' → ' + d.target_date + ' INCOMPLETE: ' + d.reason +
      (d.base_contract ? '（' + d.base_contract + ' → ' + d.target_contract + '）' : ''));
    continue;
  }
  console.log('  ' + d.file + ' ' + d.pred_date + ' → ' + d.target_date + ' ' + d.contract +
    ' | 技' + d.direction + '(' + d.direction_raw + ')' + (d.fundamental ? '/基' + d.fundamental + '(' + d.layer + ')' : '') +
    ' | ' + (d.g5.counted ? (d.g5.correct ? '✓' : '✗') : '中') +
    ' | 收' + d.base_close + '→' + d.target.c + ' 实际' + (d.actual_move === 'up' ? '涨' : d.actual_move === 'down' ? '跌' : '平') +
    ' | 覆盖' + (d.g6 ? d.g6.coverage : '-') + (d.g6 && d.g6.contained ? '★' : '') +
    ' | W=' + d.winkler_1d + '/朴素' + d.naive_winkler);
}
for (const w of warnings) console.log('  ⚠ ' + w);
console.log('输出: ' + path.relative(ROOT, OUT_FILE));
