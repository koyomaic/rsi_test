// g5g6-metrics.js — G5/G6 前瞻样本指标计算（framework §8.2 逐字口径）
// 采纳自 fg_researcher 的实践：Winkler 区间评分 + 朴素基线对照（always_long/always_short/persist + 昨日高低区间）
// 纪律：只统计真实前瞻样本（glass/daily 日报链），回测数据不进本账。
// 价格解析：多源合并——各报告"近N日表格"行（已收盘验证数据）优先级最高且后报覆盖前报；
//           报告自身当日快照仅当文本标注"完整日K/已收盘"时才采纳（防盘中快照混入收盘价）。
// 用法：node genesis/scripts/g5g6-metrics.js   输出：glass/research/g5g6/metrics.json

const fs = require('fs');
const path = require('path');

const DAILY_DIR = 'D:/SFI/glass/daily';
const OUT_DIR = 'D:/SFI/glass/research/g5g6';
const ALPHA = 0.1; // Winkler 名义覆盖率 90%（与 fg_researcher 口径一致）

const files = fs.readdirSync(DAILY_DIR).filter(f => /^\d{8}\.md$/.test(f)).sort();
const texts = files.map(f => fs.readFileSync(path.join(DAILY_DIR, f), 'utf8'));
const dateOf = f => f.replace('.md', '');
const mdOf = iso => iso.slice(4, 6) + '-' + iso.slice(6, 8); // YYYYMMDD -> MM-DD

// ---------- 第一遍：从所有报告构建价格序列（date -> {o,h,l,c,src}） ----------
const priceMap = new Map();
function putPrice(date, o, h, l, c, src, priority) {
  const prev = priceMap.get(date);
  if (!prev || priority >= prev.priority) priceMap.set(date, { o, h, l, c, src, priority });
}
// 1) 近N日表格行（已收盘数据；后报 priority 更高）
texts.forEach((t, idx) => {
  for (const m of t.matchAll(/\|\s*(\d{2}-\d{2})\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)/g)) {
    putPrice('2026' + m[1].replace('-', ''), +m[2], +m[3], +m[4], +m[5], '表:' + files[idx], 100 + idx);
  }
});
// 2) 报告自身当日完整K（严格校验：匹配位置前最近的日期令牌必须等于本报告日期）
//    防两类错配：①前一日的K线行被误记为当日；②报告标题/元信息里的日期混入上下文
texts.forEach((t, idx) => {
  const date = dateOf(files[idx]);
  const want = mdOf(date); // MM-DD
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
        putPrice(date, vals[0], vals[1], vals[2], vals[3], kind + '式:' + files[idx], pri + idx);
        done = true; break;
      }
    }
    if (done) break;
  }
});

// ---------- 第二遍：逐报告提取方向/区间/基本面方向 ----------
function parseView(idx) {
  const t = texts[idx];
  const r = { file: files[idx], date: dateOf(files[idx]) };
  const techStart = Math.max(t.lastIndexOf('### 技术研判'), t.indexOf('## 明日研判'));
  const stratIdx = t.indexOf('## 明日策略');
  const seg = t.slice(techStart >= 0 ? techStart : 0, stratIdx > 0 ? stratIdx : undefined);
  let m = seg.match(/技术方向\s*[=＝:：]\s*(偏多|偏空|中性)/)
     || seg.match(/\*\*方向[：:]\s*(偏多|偏空|中性)/)
     || seg.match(/方向[：:]\s*(偏多|偏空|中性)/)
     || seg.match(/技术\s*(偏多|偏空)/)
     || seg.match(/方向\s*(偏多|偏空|中性)/)
     || seg.match(/方向[：:]\s*(多|空)/);
  if (m) r.direction = m[1] === '多' ? '偏多' : m[1] === '空' ? '偏空' : m[1];
  else r.direction = null;
  // 基本面方向（v5 因子表；v1–v4 无）
  const fm = t.match(/fundamental_direction[：:]\s*(偏多|偏空|中性)/);
  r.fundamental = fm ? fm[1] : null;
  // 区间
  m = t.match(/核心运行区间\s*\*?\*?\s*([0-9.]+)\s*[–—-]\s*([0-9.]+)/);
  if (m) { r.range = [+m[1], +m[2]]; r.range_kind = '核心区间'; }
  else {
    const s2 = t.match(/S2\s*[=＝:：]\s*([0-9.]+)/), r2 = t.match(/R2\s*[=＝:：]\s*([0-9.]+)/);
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

// ---------- 配对结算 ----------
const days = [];
for (let i = 0; i < files.length - 1; i++) {
  const v = views[i];
  const base = priceMap.get(v.date), tgt = priceMap.get(views[i + 1].date);
  if (!base || !tgt || !v.direction) {
    days.push({ pred_date: v.date, target_date: views[i + 1].date, status: 'INCOMPLETE',
      reason: !v.direction ? '方向未解析' : (!base ? '基日K缺失' : '目标日K缺失') });
    continue;
  }
  const d = {
    pred_date: v.date, target_date: views[i + 1].date,
    direction: v.direction, fundamental: v.fundamental,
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
  const prevUp = ok[i - 1].target.c > ok[i - 1].base_close;
  const pred = prevUp ? '偏多' : '偏空';
  if (ok[i].direction === pred) pH++; pN++;
}
const conflictDays = ok.filter(x => x.layer === '反向冲突');
const agreeDays = ok.filter(x => x.layer === '一致');

const summary = {
  window: { first: files[0].replace('.md', ''), last: files[files.length - 1].replace('.md', '') },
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
};

const out = {
  generated_at: new Date().toISOString().slice(0, 19).replace('T', ' '),
  script: 'genesis/scripts/g5g6-metrics.js',
  framework_ref: 'glass/framework.md §8.2（G5/G6 逐字口径）',
  adopted_practices: 'Winkler(α=0.1) + 朴素基线 + 分层一致性统计（吸收自 fg_researcher 双轨实践）',
  price_sources: [...priceMap.entries()].map(([d, v]) => d + '←' + v.src).join(' | '),
  days, summary,
};
fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(path.join(OUT_DIR, 'metrics.json'), JSON.stringify(out, null, 2), 'utf8');

console.log('===== G5/G6 前瞻样本指标（' + out.generated_at + '）=====');
console.log('窗口:', summary.window.first, '→', summary.window.last, '| 有效对:', ok.length);
console.log('G5: 非中性', nn.length, '/ 有效', ok.length, '| 正确', hit.length, '| 准确率', summary.g5.accuracy,
  '| coverage', summary.g5.direction_coverage, '|', summary.g5.sample_discipline);
console.log('G6: 样本', g6.length, '| 平均覆盖率', summary.g6.mean_coverage, '| 完整容纳率', summary.g6.full_contain_rate,
  '| Winkler', summary.g6.mean_winkler_1d, 'vs 朴素', summary.g6.naive_mean_winkler);
console.log('基线: long', summary.baselines.always_long, '| short', summary.baselines.always_short,
  '| persist', summary.baselines.persist, '| 层间: 冲突日', summary.layers.conflict_days, '准确率', summary.layers.conflict_g5,
  '一致日', summary.layers.agree_days, '准确率', summary.layers.agree_g5);
for (const d of days) {
  if (d.status === 'INCOMPLETE') { console.log('  ' + d.pred_date + ' → ' + d.target_date + ' INCOMPLETE: ' + d.reason); continue; }
  console.log('  ' + d.pred_date + ' → ' + d.target_date + ' | 技' + d.direction + (d.fundamental ? '/基' + d.fundamental + '(' + d.layer + ')' : '') +
    ' | ' + (d.g5.counted ? (d.g5.correct ? '✓' : '✗') : '中') +
    ' | 实际' + (d.actual_move === 'up' ? '涨' : d.actual_move === 'down' ? '跌' : '平') +
    ' | 覆盖' + (d.g6 ? d.g6.coverage : '-') + (d.g6 && d.g6.contained ? '★' : '') +
    ' | W=' + d.winkler_1d + '/朴素' + d.naive_winkler);
}
console.log('输出: glass/research/g5g6/metrics.json');
